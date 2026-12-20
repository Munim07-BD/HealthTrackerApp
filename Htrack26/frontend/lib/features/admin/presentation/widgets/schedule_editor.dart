import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// The server's time zone list and suggested default, loaded once per app run.
class TimezoneCatalog {
  final String defaultZone;
  final List<String> zones;

  const TimezoneCatalog(this.defaultZone, this.zones);

  static Future<TimezoneCatalog>? _cached;

  static Future<TimezoneCatalog> load() => _cached ??= _fetch();

  static Future<TimezoneCatalog> _fetch() async {
    try {
      final response = await ApiService.adminRequest('timezones');
      final zones = (response['timezones'] as List? ?? const []).map((z) => '$z').toList();
      return TimezoneCatalog('${response['default'] ?? 'UTC'}', zones);
    } catch (_) {
      _cached = null; // try again next time
      rethrow;
    }
  }
}

const _dayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const _endOfDay = 24 * 60;

/// One opening on one weekday, in minutes after midnight (end may be 1440 = 24:00).
class _Range {
  int day;
  int start;
  int end;

  _Range(this.day, this.start, this.end);

  factory _Range.fromJson(Map<String, dynamic> json) =>
      _Range((json['day'] as num).toInt(), _parse('${json['start']}'), _parse('${json['end']}'));

  Map<String, dynamic> toJson() => {'day': day, 'start': _format(start), 'end': _format(end)};
}

int _parse(String hhmm) {
  final parts = hhmm.split(':');
  return int.parse(parts[0]) * 60 + int.parse(parts[1]);
}

String _format(int minutes) =>
    '${(minutes ~/ 60).toString().padLeft(2, '0')}:${(minutes % 60).toString().padLeft(2, '0')}';

/// Edits a doctor's weekly access hours: what they open (saved prescriptions,
/// medical reports or both), the time zone and per-day windows.
///
/// [initial] is `{enabled, prescriptions, reports, timezone, windows}` as the API returns it.
/// [onSave] receives the body for `PUT .../prescription-access`.
class ScheduleEditor extends StatefulWidget {
  final Map<String, dynamic>? initial;
  final String defaultTimezone;
  final List<String> timezones;
  final Future<void> Function(Map<String, dynamic> body) onSave;
  final String saveLabel;

  /// True when [initial] is only a starting point (e.g. copied from the
  /// default hours) and still has to be saved.
  final bool startDirty;

  const ScheduleEditor({
    super.key,
    required this.initial,
    required this.defaultTimezone,
    required this.timezones,
    required this.onSave,
    this.saveLabel = 'Save hours',
    this.startDirty = false,
  });

  @override
  State<ScheduleEditor> createState() => _ScheduleEditorState();
}

class _ScheduleEditorState extends State<ScheduleEditor> {
  late bool _prescriptions;
  late bool _reports;
  bool get _enabled => _prescriptions || _reports;
  late String _timezone;
  late List<_Range> _ranges;
  bool _saving = false;
  bool _dirty = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final initial = widget.initial;
    final windows = mapList(initial?['windows']);
    final enabled = initial == null ? true : initial['enabled'] != false;
    // Older schedules have no flags: "enabled" meant prescriptions.
    _prescriptions = enabled && (initial?['prescriptions'] ?? true) != false;
    _reports = enabled && initial?['reports'] == true;
    _timezone = '${initial?['timezone'] ?? ''}'.trim();
    if (_timezone.isEmpty) _timezone = widget.defaultTimezone;
    _ranges = windows.isEmpty ? _weekdays9to5() : windows.map(_Range.fromJson).toList();
    // A brand new schedule starts with a suggestion, which still needs saving.
    _dirty = windows.isEmpty || widget.startDirty;
  }

  static List<_Range> _weekdays9to5() => [for (var d = 0; d < 5; d++) _Range(d, 9 * 60, 17 * 60)];

  void _change(VoidCallback update) {
    setState(() {
      update();
      _dirty = true;
      _error = null;
    });
  }

  void _preset(String name) {
    _change(() {
      switch (name) {
        case 'weekdays':
          _ranges = _weekdays9to5();
        case 'daytime':
          _ranges = [for (var d = 0; d < 7; d++) _Range(d, 8 * 60, 20 * 60)];
        case 'always':
          _ranges = [for (var d = 0; d < 7; d++) _Range(d, 0, _endOfDay)];
        case 'clear':
          _ranges = [];
      }
    });
  }

  void _copyToAll(int fromDay) {
    final source = _ranges.where((r) => r.day == fromDay).toList();
    _change(() {
      _ranges = [
        for (var d = 0; d < 7; d++)
          for (final r in source) _Range(d, r.start, r.end),
      ];
    });
  }

  Future<int?> _pickTime(int minutes, {required bool isEnd}) async {
    final shown = minutes >= _endOfDay ? 0 : minutes;
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: shown ~/ 60, minute: shown % 60),
      helpText: isEnd ? 'END TIME (00:00 = MIDNIGHT)' : 'START TIME',
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );
    if (picked == null) return null;
    final value = picked.hour * 60 + picked.minute;
    // An end of 00:00 means "until midnight".
    return isEnd && value == 0 ? _endOfDay : value;
  }

  Future<void> _editStart(_Range range) async {
    final value = await _pickTime(range.start, isEnd: false);
    if (value != null) _change(() => range.start = value);
  }

  Future<void> _editEnd(_Range range) async {
    final value = await _pickTime(range.end, isEnd: true);
    if (value != null) _change(() => range.end = value);
  }

  void _addRange(int day) {
    final existing = _ranges.where((r) => r.day == day).toList()..sort((a, b) => a.start.compareTo(b.start));
    if (existing.isEmpty) {
      _change(() => _ranges.add(_Range(day, 9 * 60, 17 * 60)));
      return;
    }
    final last = existing.last;
    if (last.end >= _endOfDay) {
      setState(() => _error = '${_dayNames[day]} is already open until midnight.');
      return;
    }
    final start = last.end;
    final end = (start + 60).clamp(start + 1, _endOfDay);
    _change(() => _ranges.add(_Range(day, start, end)));
  }

  String? _validate() {
    if (!widget.timezones.contains(_timezone) && widget.timezones.isNotEmpty) {
      return 'Choose a time zone from the list.';
    }
    if (_enabled && _ranges.isEmpty) {
      return 'Add at least one time window, or turn off both prescriptions and medical reports.';
    }
    for (var d = 0; d < 7; d++) {
      final day = _ranges.where((r) => r.day == d).toList()..sort((a, b) => a.start.compareTo(b.start));
      for (var i = 0; i < day.length; i++) {
        if (day[i].start >= day[i].end) {
          return '${_dayNames[d]}: the end time must be later than the start time.';
        }
        if (i > 0 && day[i].start < day[i - 1].end) {
          return '${_dayNames[d]}: two time windows overlap.';
        }
      }
    }
    return null;
  }

  Future<void> _save() async {
    final problem = _validate();
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final sorted = [..._ranges]..sort((a, b) => a.day != b.day ? a.day.compareTo(b.day) : a.start.compareTo(b.start));
      await widget.onSave({
        'enabled': _enabled,
        'prescriptions': _prescriptions,
        'reports': _reports,
        'timezone': _timezone,
        'windows': [for (final r in sorted) r.toJson()],
      });
      if (mounted) setState(() => _dirty = false);
    } catch (e) {
      if (mounted) setState(() => _error = Fmt.errorText(e));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('What the doctor can open', style: TextStyle(fontWeight: FontWeight.w600)),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _prescriptions,
              onChanged: _saving ? null : (value) => _change(() => _prescriptions = value),
              secondary: const Icon(Icons.receipt_long_outlined),
              title: const Text('Saved prescriptions'),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _reports,
              onChanged: _saving ? null : (value) => _change(() => _reports = value),
              secondary: const Icon(Icons.description_outlined),
              title: const Text('Medical reports'),
              subtitle: const Text('The PDFs and photos of lab reports the patient uploaded.'),
            ),
            Text(
              _enabled
                  ? 'These can be opened only inside the hours below, and only for patients who share data with the doctor.'
                  : 'Nothing can be opened while both are off.',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
            ),
            const SizedBox(height: 8),
            _TimezoneField(
              value: _timezone,
              options: widget.timezones,
              enabled: !_saving,
              onChanged: (value) => _change(() => _timezone = value),
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                ActionChip(label: const Text('Weekdays 09:00–17:00'), onPressed: () => _preset('weekdays')),
                ActionChip(label: const Text('Every day 08:00–20:00'), onPressed: () => _preset('daytime')),
                ActionChip(label: const Text('Around the clock'), onPressed: () => _preset('always')),
                ActionChip(label: const Text('Clear all'), onPressed: () => _preset('clear')),
              ],
            ),
            const SizedBox(height: 8),
            Opacity(
              opacity: _enabled ? 1 : 0.5,
              child: Column(
                children: [
                  for (var day = 0; day < 7; day++) ...[
                    const Divider(height: 18),
                    _dayRow(day),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
            const HintText(
              'Times are in the time zone above. To run until midnight, pick 00:00 as the end time.',
              icon: Icons.info_outline,
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: Colors.red.shade700)),
            ],
            const SizedBox(height: 14),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton.icon(
                onPressed: _saving || !_dirty ? null : _save,
                icon: _saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(_dirty ? widget.saveLabel : 'Saved'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _dayRow(int day) {
    final ranges = _ranges.where((r) => r.day == day).toList()..sort((a, b) => a.start.compareTo(b.start));
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 96,
          child: Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Text(_dayNames[day], style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
        ),
        Expanded(
          child: Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (ranges.isEmpty)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 10),
                  child: Text('Closed', style: TextStyle(color: Colors.grey.shade600)),
                ),
              for (final range in ranges)
                Container(
                  padding: const EdgeInsets.only(left: 4),
                  decoration: BoxDecoration(
                    color: Colors.teal.withValues(alpha: 0.07),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextButton(
                        onPressed: _saving ? null : () => _editStart(range),
                        child: Text(_format(range.start)),
                      ),
                      const Text('–'),
                      TextButton(
                        onPressed: _saving ? null : () => _editEnd(range),
                        child: Text(_format(range.end)),
                      ),
                      IconButton(
                        tooltip: 'Remove',
                        visualDensity: VisualDensity.compact,
                        icon: const Icon(Icons.close, size: 18),
                        onPressed: _saving ? null : () => _change(() => _ranges.remove(range)),
                      ),
                    ],
                  ),
                ),
              TextButton.icon(
                onPressed: _saving ? null : () => _addRange(day),
                icon: const Icon(Icons.add, size: 18),
                label: const Text('Add hours'),
              ),
              if (ranges.isNotEmpty)
                TextButton(
                  onPressed: _saving ? null : () => _copyToAll(day),
                  child: const Text('Copy to all days'),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Type-to-search time zone picker.
class _TimezoneField extends StatelessWidget {
  final String value;
  final List<String> options;
  final bool enabled;
  final ValueChanged<String> onChanged;

  const _TimezoneField({
    required this.value,
    required this.options,
    required this.enabled,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Autocomplete<String>(
      initialValue: TextEditingValue(text: value),
      optionsBuilder: (text) {
        final query = text.text.trim().toLowerCase().replaceAll(' ', '_');
        if (query.isEmpty) return options.take(50);
        return options.where((zone) => zone.toLowerCase().contains(query)).take(50);
      },
      onSelected: onChanged,
      fieldViewBuilder: (context, controller, focusNode, onSubmitted) => TextField(
        controller: controller,
        focusNode: focusNode,
        enabled: enabled,
        decoration: const InputDecoration(
          labelText: 'Time zone',
          helperText: 'Type a city, e.g. Dhaka, London, New_York',
          prefixIcon: Icon(Icons.public),
          border: OutlineInputBorder(),
        ),
        onChanged: (text) => onChanged(text.trim()),
        onSubmitted: (_) => onSubmitted(),
      ),
    );
  }
}
