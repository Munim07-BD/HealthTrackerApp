import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/utils/formatters.dart';

/// Reads the `prescription_access` (or `report_access`) object the API returns:
/// `{source, enabled, prescriptions, reports, timezone, windows, summary, open_now, opens_at, closes_at}`.
class AccessHours {
  final Map<String, dynamic> data;

  const AccessHours(this.data);

  factory AccessHours.from(Object? value) =>
      AccessHours(value is Map ? Map<String, dynamic>.from(value) : const {});

  String get source => '${data['source'] ?? 'none'}';
  bool get enabled => data['enabled'] == true;
  bool get openNow => data['open_now'] == true;
  bool get prescriptions => data['prescriptions'] == true;
  bool get reports => data['reports'] == true;
  bool get hasHours => source != 'none';
  String get summary => '${data['summary'] ?? 'No hours set'}';
  String get timezone => '${data['timezone'] ?? ''}';

  /// "Open now", "Closed" or "Access off".
  String get stateLabel {
    if (openNow) return 'Open now';
    if (hasHours && !enabled) return 'Access off';
    return 'Closed';
  }

  /// "Until Tue 1 Dec, 17:00", "Opens Wed 2 Dec, 09:00", or a reason.
  String get nextChange {
    if (openNow) {
      return data['closes_at'] == null ? 'No closing time' : 'Until ${Fmt.weekdayTime(data['closes_at'])}';
    }
    if (!hasHours) return 'No hours have been set';
    if (!enabled) return 'Access is turned off';
    return data['opens_at'] == null ? 'No upcoming opening' : 'Opens ${Fmt.weekdayTime(data['opens_at'])}';
  }

  /// "Custom hours" / "Default hours" / "No hours".
  String get sourceLabel => switch (source) {
        'custom' => 'Custom hours',
        'default' => 'Default hours',
        _ => 'No hours',
      };
}

/// A coloured banner: open (teal) or closed (grey/red), with hours and next change.
class AccessStatusBanner extends StatelessWidget {
  final AccessHours hours;
  final String? title;
  final Widget? trailing;

  const AccessStatusBanner(this.hours, {super.key, this.title, this.trailing});

  @override
  Widget build(BuildContext context) {
    final open = hours.openNow;
    final off = hours.hasHours && !hours.enabled;
    final color = open ? Colors.teal : (off ? Colors.red.shade700 : Colors.blueGrey);
    return Card(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: color.withValues(alpha: 0.08),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: color.withValues(alpha: 0.25)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(open ? Icons.lock_open_outlined : Icons.lock_clock_outlined, color: color),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (title != null)
                    Text(title!, style: TextStyle(color: Colors.grey.shade700, fontSize: 12)),
                  Text(
                    '${hours.stateLabel} · ${hours.nextChange}',
                    style: TextStyle(fontWeight: FontWeight.w700, color: color),
                  ),
                  const SizedBox(height: 4),
                  Text(hours.summary),
                  if (hours.openNow || hours.data['opens_at'] != null)
                    Text(
                      'Times above are shown in this device\'s time zone.',
                      style: TextStyle(color: Colors.grey.shade600, fontSize: 11),
                    ),
                ],
              ),
            ),
            ?trailing,
          ],
        ),
      ),
    );
  }
}
