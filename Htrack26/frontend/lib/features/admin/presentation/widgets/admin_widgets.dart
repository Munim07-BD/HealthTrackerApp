import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// A number with a label, e.g. "4 · Waiting for approval".
class StatTile extends StatelessWidget {
  final String label;
  final Object? value;
  final IconData icon;
  final Color? color;
  final VoidCallback? onTap;

  const StatTile({
    super.key,
    required this.label,
    required this.value,
    required this.icon,
    this.color,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final tint = color ?? Colors.teal;
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: tint.withValues(alpha: 0.12),
                foregroundColor: tint,
                child: Icon(icon),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${value ?? 0}',
                      style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                    ),
                    Text(
                      label,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
                    ),
                  ],
                ),
              ),
              if (onTap != null) Icon(Icons.chevron_right, color: Colors.grey.shade500),
            ],
          ),
        ),
      ),
    );
  }
}

/// Lays tiles out in 1-3 columns depending on the width.
class TileGrid extends StatelessWidget {
  final List<Widget> children;

  const TileGrid({super.key, required this.children});

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final columns = constraints.maxWidth >= 900
            ? 3
            : constraints.maxWidth >= 520
                ? 2
                : 1;
        const gap = 12.0;
        final width = (constraints.maxWidth - gap * (columns - 1)) / columns;
        return Wrap(
          spacing: gap,
          runSpacing: gap,
          children: [for (final child in children) SizedBox(width: width, child: child)],
        );
      },
    );
  }
}

/// A white card with a list of label/value rows.
class InfoCard extends StatelessWidget {
  final Map<String, Object?> rows;

  const InfoCard(this.rows, {super.key});

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      child: Column(
        children: [
          for (final entry in rows.entries)
            ListTile(
              dense: true,
              title: Text(entry.key, style: TextStyle(color: Colors.grey.shade700)),
              subtitle: SelectableText(
                '${entry.value == null || '${entry.value}'.isEmpty ? 'Not provided' : entry.value}',
                style: const TextStyle(fontSize: 15, color: Colors.black87),
              ),
            ),
        ],
      ),
    );
  }
}

/// Asks for a note. Returns the trimmed text ('' if left empty and optional),
/// or null if the admin cancelled.
Future<String?> askNote(
  BuildContext context, {
  required String title,
  required String message,
  required String confirmLabel,
  String label = 'Note (optional)',
  bool required = false,
  bool destructive = false,
}) {
  return showDialog<String>(
    context: context,
    builder: (_) => _NoteDialog(
      title: title,
      message: message,
      confirmLabel: confirmLabel,
      label: label,
      required: required,
      destructive: destructive,
    ),
  );
}

class _NoteDialog extends StatefulWidget {
  final String title;
  final String message;
  final String confirmLabel;
  final String label;
  final bool required;
  final bool destructive;

  const _NoteDialog({
    required this.title,
    required this.message,
    required this.confirmLabel,
    required this.label,
    required this.required,
    required this.destructive,
  });

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _note = TextEditingController();
  String? _error;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  void _confirm() {
    final text = _note.text.trim();
    if (widget.required && text.length < 3) {
      setState(() => _error = 'Please give a reason (at least 3 characters).');
      return;
    }
    Navigator.pop(context, text);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            HintText(widget.message),
            const SizedBox(height: 14),
            TextField(
              controller: _note,
              autofocus: true,
              maxLines: 3,
              maxLength: 1000,
              decoration: InputDecoration(
                labelText: widget.label,
                errorText: _error,
                border: const OutlineInputBorder(),
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(
          style: widget.destructive
              ? FilledButton.styleFrom(backgroundColor: Colors.red.shade700)
              : null,
          onPressed: _confirm,
          child: Text(widget.confirmLabel),
        ),
      ],
    );
  }
}

Future<bool> confirmAction(
  BuildContext context, {
  required String title,
  required String message,
  required String confirmLabel,
  bool destructive = false,
}) async {
  final confirmed = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: SizedBox(width: 420, child: Text(message)),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(
          style: destructive ? FilledButton.styleFrom(backgroundColor: Colors.red.shade700) : null,
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(confirmLabel),
        ),
      ],
    ),
  );
  return confirmed == true;
}

IconData _activityIcon(String action) {
  if (action.startsWith('doctor_approved')) return Icons.verified_outlined;
  if (action.startsWith('doctor_rejected')) return Icons.block_outlined;
  if (action.contains('suspended') || action.contains('deactivated')) return Icons.pause_circle_outline;
  if (action.contains('reactivated')) return Icons.play_circle_outline;
  if (action.contains('hours')) return Icons.schedule_outlined;
  if (action.contains('password')) return Icons.key_outlined;
  if (action.startsWith('admin')) return Icons.admin_panel_settings_outlined;
  return Icons.history;
}

/// One admin audit-log entry.
class ActivityTile extends StatelessWidget {
  final Map<String, dynamic> entry;
  final VoidCallback? onTap;

  const ActivityTile(this.entry, {super.key, this.onTap});

  @override
  Widget build(BuildContext context) {
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 4),
      leading: CircleAvatar(
        radius: 18,
        backgroundColor: Colors.teal.withValues(alpha: 0.1),
        foregroundColor: Colors.teal.shade700,
        child: Icon(_activityIcon('${entry['action']}'), size: 19),
      ),
      title: Text('${entry['message']}'),
      subtitle: Text('${entry['admin_name']} · ${Fmt.dateTime(entry['created_at'])}'),
      onTap: onTap,
    );
  }
}

/// Activity entries in a card, or a hint when there are none.
class ActivityCard extends StatelessWidget {
  final List<Map<String, dynamic>> entries;
  final String emptyText;

  const ActivityCard(this.entries, {super.key, this.emptyText = 'Nothing recorded yet.'});

  @override
  Widget build(BuildContext context) {
    if (entries.isEmpty) return HintText(emptyText);
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        child: Column(
          children: [
            for (var i = 0; i < entries.length; i++) ...[
              if (i > 0) const Divider(height: 1),
              ActivityTile(entries[i]),
            ],
          ],
        ),
      ),
    );
  }
}

/// A search box that matches the rest of the portal.
class SearchField extends StatelessWidget {
  final TextEditingController controller;
  final String hint;
  final ValueChanged<String> onChanged;

  const SearchField({
    super.key,
    required this.controller,
    required this.hint,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      decoration: InputDecoration(
        prefixIcon: const Icon(Icons.search),
        hintText: hint,
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide.none,
        ),
      ),
      onChanged: onChanged,
    );
  }
}

/// Loads a list page by page with a "Load more" button.
///
/// Give it a new [Key] to start again from the first page (e.g. when a filter
/// changes). [onResponse] receives each raw response, e.g. to read counts.
class PagedColumn extends StatefulWidget {
  final Future<Map<String, dynamic>> Function(int offset) load;
  final String itemsKey;
  final String totalKey;
  final Widget Function(BuildContext context, Map<String, dynamic> item) itemBuilder;
  final Widget empty;
  final void Function(Map<String, dynamic> response)? onResponse;

  const PagedColumn({
    super.key,
    required this.load,
    required this.itemsKey,
    required this.totalKey,
    required this.itemBuilder,
    required this.empty,
    this.onResponse,
  });

  @override
  State<PagedColumn> createState() => _PagedColumnState();
}

class _PagedColumnState extends State<PagedColumn> {
  final List<Map<String, dynamic>> _items = [];
  int _total = 0;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _next();
  }

  Future<void> _next() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final response = await widget.load(_items.length);
      if (!mounted) return;
      widget.onResponse?.call(response);
      setState(() {
        _items.addAll(mapList(response[widget.itemsKey]));
        _total = (response[widget.totalKey] as num?)?.toInt() ?? _items.length;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = Fmt.errorText(e);
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_items.isEmpty && _loading) {
      return const Padding(
        padding: EdgeInsets.all(40),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    if (_items.isEmpty && _error != null) {
      return Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          children: [
            Text(_error!, textAlign: TextAlign.center),
            TextButton(onPressed: _next, child: const Text('Retry')),
          ],
        ),
      );
    }
    if (_items.isEmpty) return widget.empty;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final item in _items) widget.itemBuilder(context, item),
        const SizedBox(height: 8),
        if (_error != null)
          Text(_error!, textAlign: TextAlign.center, style: TextStyle(color: Colors.red.shade700)),
        if (_items.length < _total)
          Center(
            child: _loading
                ? const Padding(
                    padding: EdgeInsets.all(12),
                    child: CircularProgressIndicator(),
                  )
                : OutlinedButton(
                    onPressed: _next,
                    child: Text('Load more (${_total - _items.length} left)'),
                  ),
          )
        else
          Center(
            child: Text(
              'Showing all $_total',
              style: TextStyle(color: Colors.grey.shade600, fontSize: 12),
            ),
          ),
      ],
    );
  }
}

/// A big empty-state card.
class EmptyCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String message;

  const EmptyCard({super.key, required this.icon, required this.title, required this.message});

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Colors.white,
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          children: [
            Icon(icon, size: 46, color: Colors.teal.shade300),
            const SizedBox(height: 12),
            Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(message, textAlign: TextAlign.center, style: TextStyle(color: Colors.grey.shade700)),
          ],
        ),
      ),
    );
  }
}

/// Runs an admin action, shows its message (or error) and calls [onDone].
Future<void> runAdminAction(
  BuildContext context,
  Future<Map<String, dynamic>> Function() action, {
  VoidCallback? onDone,
}) async {
  try {
    final response = await action();
    if (!context.mounted) return;
    showSnack(context, '${response['message'] ?? 'Done.'}');
    onDone?.call();
  } catch (e) {
    if (context.mounted) showSnack(context, Fmt.errorText(e), isError: true);
  }
}
