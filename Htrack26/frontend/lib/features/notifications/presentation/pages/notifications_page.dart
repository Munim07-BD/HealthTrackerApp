import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Trend alerts and sharing/referral updates, for a patient or a doctor.
class NotificationsPage extends StatefulWidget {
  final bool doctor;

  const NotificationsPage({super.key, this.doctor = false});

  @override
  State<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends State<NotificationsPage> {
  late Future<Map<String, dynamic>> _data = _load();

  Future<Map<String, dynamic>> _request(String path, {String method = 'GET'}) => widget.doctor
      ? ApiService.doctorRequest(path, method: method)
      : ApiService.patientRequest(path, method: method);

  Future<Map<String, dynamic>> _load() => _request('notifications');

  void _reload() => setState(() => _data = _load());

  Future<void> _open(Map<String, dynamic> note) async {
    try {
      if (note['read_at'] == null) await _request('notifications/${note['id']}/read', method: 'POST');
    } catch (_) {
      // Still open the link; the read mark is not essential.
    }
    if (!mounted) return;
    final link = note['link'];
    if (link is String && link.isNotEmpty) {
      context.go(link);
    } else {
      _reload();
    }
  }

  Future<void> _readAll() async {
    try {
      await _request('notifications/read-all', method: 'POST');
      _reload();
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    }
  }

  static IconData _icon(String kind) => switch (kind) {
        'trend_alert' => Icons.trending_up,
        'referral' => Icons.forward_to_inbox_outlined,
        'care_team' => Icons.group_add_outlined,
        'shared' => Icons.share_outlined,
        _ => Icons.notifications_outlined,
      };

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _data,
      onRetry: _reload,
      builder: (context, data) {
        final notes = mapList(data['notifications']);
        final unread = (data['unread'] as num?)?.toInt() ?? 0;
        return RefreshIndicator(
          onRefresh: () async => _reload(),
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Row(
                children: [
                  Expanded(
                    child: HintText(
                      unread == 0 ? 'You are all caught up.' : '$unread unread',
                      icon: Icons.notifications_outlined,
                    ),
                  ),
                  if (unread > 0)
                    TextButton.icon(
                      onPressed: _readAll,
                      icon: const Icon(Icons.done_all),
                      label: const Text('Mark all as read'),
                    ),
                ],
              ),
              if (!widget.doctor) ...[
                const SizedBox(height: 4),
                const HintText(
                  'Trend alerts point out possible trends in your saved results. '
                  'They are not a diagnosis: please consult a doctor.',
                  icon: Icons.info_outline,
                ),
              ],
              const SizedBox(height: 12),
              if (notes.isEmpty)
                const Card(
                  color: Colors.white,
                  elevation: 0,
                  child: Padding(
                    padding: EdgeInsets.all(28),
                    child: Text('No notifications yet.', textAlign: TextAlign.center),
                  ),
                ),
              for (final note in notes)
                Card(
                  color: note['read_at'] == null ? Colors.teal.withValues(alpha: 0.06) : Colors.white,
                  elevation: 0,
                  margin: const EdgeInsets.only(bottom: 10),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                  child: ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    leading: CircleAvatar(
                      backgroundColor: note['kind'] == 'trend_alert'
                          ? Colors.orange.withValues(alpha: 0.15)
                          : Colors.teal.withValues(alpha: 0.12),
                      foregroundColor: note['kind'] == 'trend_alert' ? Colors.orange.shade800 : Colors.teal,
                      child: Icon(_icon('${note['kind']}')),
                    ),
                    title: Text(
                      '${note['title']}',
                      style: TextStyle(
                        fontWeight: note['read_at'] == null ? FontWeight.w700 : FontWeight.w500,
                      ),
                    ),
                    subtitle: Text('${note['message']}\n${Fmt.dateTime(note['created_at'])}'),
                    isThreeLine: true,
                    trailing: note['link'] == null ? null : const Icon(Icons.chevron_right),
                    onTap: () => _open(note),
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}
