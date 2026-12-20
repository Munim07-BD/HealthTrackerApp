import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';

/// Every saved value of one test, with the chart and the normal range.
class TestDetailPage extends StatefulWidget {
  final String testName;
  final String unit;

  const TestDetailPage({super.key, required this.testName, required this.unit});

  @override
  State<TestDetailPage> createState() => _TestDetailPageState();
}

class _TestDetailPageState extends State<TestDetailPage> {
  late Future<LabSeries?> _series = _load();

  Future<LabSeries?> _load() async {
    final result = await ApiService.patientRequest('results');
    final rows = [
      for (final r in result['results'] as List? ?? [])
        if ('${r['test_name']}'.toLowerCase() == widget.testName.toLowerCase() &&
            (widget.unit.isEmpty || '${r['unit']}'.toLowerCase() == widget.unit.toLowerCase()))
          Map<String, dynamic>.from(r as Map),
    ];
    final series = LabSeries.group(rows);
    return series.isEmpty ? null : series.first;
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<LabSeries?>(
      future: _series,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('${snapshot.error}'.replaceFirst('Exception: ', '')),
              TextButton(onPressed: () => setState(() => _series = _load()), child: const Text('Retry')),
            ]),
          );
        }
        final series = snapshot.data;
        if (series == null) {
          return Center(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('No saved ${widget.testName} values.'),
              TextButton(onPressed: () => context.go('/trends'), child: const Text('Back to Health Trends')),
            ]),
          );
        }
        final latest = series.latest;
        final previous = series.previous;
        final theme = Theme.of(context);
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                Expanded(child: Text(series.name, style: theme.textTheme.headlineSmall)),
                RangeChip(latest.status),
              ],
            ),
            const SizedBox(height: 8),
            Text.rich(TextSpan(children: [
              TextSpan(
                text: fmtNum(latest.value),
                style: theme.textTheme.headlineMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: latest.status == RangeStatus.unknown ? null : latest.status.color,
                ),
              ),
              TextSpan(text: '  ${series.unit}', style: theme.textTheme.titleMedium),
            ])),
            Text(
              [
                'Latest on ${longDate(latest.date)}',
                'Normal ${rangeText(latest.low, latest.high)}',
                if (previous != null)
                  '${latest.value >= previous.value ? '+' : ''}${fmtNum(latest.value - previous.value)} since ${shortDate(previous.date)}',
              ].join(' · '),
              style: TextStyle(color: Colors.grey.shade700),
            ),
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(8, 20, 20, 8),
                child: SizedBox(height: 260, child: LabChart(series: series)),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'The green band is the normal range printed on your latest report. Red dots are outside it.',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
            ),
            const SizedBox(height: 16),
            Text('All readings', style: theme.textTheme.titleMedium),
            Card(
              child: Column(children: [
                for (final r in series.readings.reversed)
                  ListTile(
                    title: Text('${fmtNum(r.value)} ${series.unit}'),
                    subtitle: Text(
                      '${longDate(r.date)} · normal ${rangeText(r.low, r.high)}'
                      '${r.reportedName != null && r.reportedName != series.name ? ' · printed as "${r.reportedName}"' : ''}',
                    ),
                    trailing: RangeChip(r.status),
                    onTap: r.reportId == null ? null : () => context.go('/reports/${r.reportId}'),
                  ),
              ]),
            ),
            const SizedBox(height: 12),
            Text(
              'Health Trends describes your saved values. It is not a diagnosis. Talk to a doctor about any result that worries you.',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
            ),
          ],
        );
      },
    );
  }
}
