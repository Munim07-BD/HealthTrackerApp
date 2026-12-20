import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';

/// Lab values: in/out of reference range, readable numbers and a chart with
/// the normal range drawn as a green band.

const Color _good = Color(0xFF00796B);
const Color _goodBg = Color(0xFFE0F2F1);
const Color _alert = Color(0xFFC62828);
const Color _alertBg = Color(0xFFFFEBEE);
const Color _neutral = Color(0xFF5F5F6B);
const Color _neutralBg = Color(0xFFEDEDF3);

enum RangeStatus { inRange, below, above, unknown }

RangeStatus rangeStatus(double value, double? low, double? high) {
  if (low == null && high == null) return RangeStatus.unknown;
  if (low != null && value < low) return RangeStatus.below;
  if (high != null && value > high) return RangeStatus.above;
  return RangeStatus.inRange;
}

extension RangeStatusStyle on RangeStatus {
  bool get isOut => this == RangeStatus.below || this == RangeStatus.above;

  String get label => switch (this) {
        RangeStatus.inRange => 'In range',
        RangeStatus.below => 'Below range',
        RangeStatus.above => 'Above range',
        RangeStatus.unknown => 'No range',
      };

  Color get color => switch (this) {
        RangeStatus.inRange => _good,
        RangeStatus.below || RangeStatus.above => _alert,
        RangeStatus.unknown => _neutral,
      };

  Color get background => switch (this) {
        RangeStatus.inRange => _goodBg,
        RangeStatus.below || RangeStatus.above => _alertBg,
        RangeStatus.unknown => _neutralBg,
      };
}

double? toDouble(Object? v) => v is num ? v.toDouble() : double.tryParse('${v ?? ''}');

/// 118.0 -> "118", 13.25 -> "13.25"
String fmtNum(double n) => n.toStringAsFixed(2).replaceFirst(RegExp(r'\.?0+$'), '');

String rangeText(double? low, double? high) {
  if (low != null && high != null) return '${fmtNum(low)} – ${fmtNum(high)}';
  if (high != null) return 'Under ${fmtNum(high)}';
  if (low != null) return 'Over ${fmtNum(low)}';
  return 'No range';
}

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

String shortDate(DateTime d) => '${d.day} ${_months[d.month - 1]}';

String longDate(DateTime d) => '${d.day} ${_months[d.month - 1]} ${d.year}';

String monthYear(DateTime d) => '${_months[d.month - 1]} ${d.year % 100}';

/// "In range", "Above range"... as a small coloured pill.
class RangeChip extends StatelessWidget {
  final RangeStatus status;

  const RangeChip(this.status, {super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: status.background, borderRadius: BorderRadius.circular(12)),
      child: Text(
        status.label,
        style: TextStyle(color: status.color, fontWeight: FontWeight.w600, fontSize: 13),
      ),
    );
  }
}

/// One saved value of a test.
class LabReading {
  final int? id;
  final DateTime date;
  final double value;
  final double? low;
  final double? high;
  final String? reportedName;
  final int? reportId;

  const LabReading({
    this.id,
    required this.date,
    required this.value,
    this.low,
    this.high,
    this.reportedName,
    this.reportId,
  });

  RangeStatus get status => rangeStatus(value, low, high);

  /// From an API result row (`test_date`, `value`, `reference_low`, `reference_high`).
  factory LabReading.fromResult(Map<String, dynamic> r) => LabReading(
        id: (r['id'] as num?)?.toInt(),
        date: DateTime.tryParse('${r['test_date']}') ?? DateTime.now(),
        value: toDouble(r['value']) ?? 0,
        low: toDouble(r['reference_low']),
        high: toDouble(r['reference_high']),
        reportedName: r['reported_name'] as String?,
        reportId: (r['report_id'] as num?)?.toInt(),
      );
}

/// All saved values of one test in one unit, oldest first.
class LabSeries {
  final String name;
  final String unit;
  final List<LabReading> readings;

  const LabSeries({required this.name, required this.unit, required this.readings});

  LabReading get latest => readings.last;

  LabReading? get previous => readings.length > 1 ? readings[readings.length - 2] : null;

  /// Groups API result rows by test name and unit (ignoring capital letters).
  static List<LabSeries> group(Iterable<Map<String, dynamic>> rows) {
    final groups = <String, List<Map<String, dynamic>>>{};
    for (final r in rows) {
      final key = '${'${r['test_name']}'.toLowerCase().trim()}|${'${r['unit']}'.toLowerCase().trim()}';
      groups.putIfAbsent(key, () => []).add(r);
    }
    final series = [
      for (final g in groups.values)
        LabSeries(
          name: '${g.last['test_name']}',
          unit: '${g.last['unit']}',
          readings: [for (final r in g) LabReading.fromResult(r)]
            ..sort((a, b) {
              final byDate = a.date.compareTo(b.date);
              return byDate != 0 ? byDate : (a.id ?? 0).compareTo(b.id ?? 0);
            }),
        ),
    ];
    series.sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    return series;
  }
}

/// Values over time, with the latest normal range as a green band and
/// out-of-range readings as red dots. With [compact] it becomes a sparkline.
class LabChart extends StatelessWidget {
  final LabSeries series;
  final bool compact;

  const LabChart({super.key, required this.series, this.compact = false});

  @override
  Widget build(BuildContext context) {
    final readings = series.readings;
    final n = readings.length;
    final latest = series.latest;
    final low = latest.low;
    final high = latest.high;
    final values = [...readings.map((r) => r.value), if (!compact && low != null) low, if (!compact && high != null) high];
    var minY = values.reduce(math.min);
    var maxY = values.reduce(math.max);
    final pad = (maxY - minY) == 0 ? (maxY.abs() * 0.1 + 1) : (maxY - minY) * 0.15;
    minY -= pad;
    maxY += pad;

    final latestColor = latest.status == RangeStatus.unknown ? Colors.teal : latest.status.color;
    final labelStyle = TextStyle(fontSize: 11, color: Colors.grey.shade700);
    final step = math.max(1, (n / 6).ceil());

    return LineChart(
      LineChartData(
        minX: 0,
        maxX: math.max(n - 1, 1).toDouble(),
        minY: minY,
        maxY: maxY,
        gridData: FlGridData(show: !compact, drawVerticalLine: false),
        borderData: FlBorderData(show: false),
        lineTouchData: LineTouchData(
          enabled: !compact,
          touchTooltipData: LineTouchTooltipData(
            getTooltipItems: (spots) => [
              for (final s in spots)
                LineTooltipItem(
                  '${fmtNum(s.y)} ${series.unit}\n${longDate(readings[s.x.toInt()].date)}',
                  const TextStyle(color: Colors.white, fontSize: 12),
                ),
            ],
          ),
        ),
        rangeAnnotations: RangeAnnotations(
          horizontalRangeAnnotations: [
            if (!compact && (low != null || high != null))
              HorizontalRangeAnnotation(y1: low ?? minY, y2: high ?? maxY, color: _goodBg),
          ],
        ),
        titlesData: compact
            ? const FlTitlesData(show: false)
            : FlTitlesData(
                topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                leftTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    reservedSize: 44,
                    interval: (maxY - minY) / 4,
                    getTitlesWidget: (value, meta) => Text(fmtNum(value), style: labelStyle),
                  ),
                ),
                bottomTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    reservedSize: 32,
                    interval: 1,
                    getTitlesWidget: (value, meta) {
                      final i = value.toInt();
                      if (value != i.toDouble() || i < 0 || i >= n || i % step != 0) {
                        return const SizedBox.shrink();
                      }
                      return Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(shortDate(readings[i].date), style: labelStyle),
                      );
                    },
                  ),
                ),
              ),
        lineBarsData: [
          LineChartBarData(
            spots: [for (var i = 0; i < n; i++) FlSpot(i.toDouble(), readings[i].value)],
            isCurved: false,
            color: compact ? latestColor : Colors.teal,
            barWidth: 3,
            dotData: FlDotData(
              show: !compact || n == 1,
              getDotPainter: (spot, percent, bar, index) {
                final st = readings[index].status;
                return FlDotCirclePainter(
                  radius: 5,
                  color: st == RangeStatus.unknown ? Colors.teal : st.color,
                  strokeWidth: 2,
                  strokeColor: Colors.white,
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

/// A simple line chart of (label, value) points, e.g. a monthly median.
class PointsChart extends StatelessWidget {
  final List<String> labels;
  final List<double> values;

  const PointsChart({super.key, required this.labels, required this.values});

  @override
  Widget build(BuildContext context) {
    final n = values.length;
    var minY = values.reduce(math.min);
    var maxY = values.reduce(math.max);
    final pad = (maxY - minY) == 0 ? (maxY.abs() * 0.1 + 1) : (maxY - minY) * 0.2;
    minY -= pad;
    maxY += pad;
    final step = math.max(1, (n / 5).ceil());
    final labelStyle = TextStyle(fontSize: 11, color: Colors.grey.shade700);
    return LineChart(
      LineChartData(
        minX: 0,
        maxX: math.max(n - 1, 1).toDouble(),
        minY: minY,
        maxY: maxY,
        gridData: const FlGridData(drawVerticalLine: false),
        borderData: FlBorderData(show: false),
        titlesData: FlTitlesData(
          topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
          rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
          leftTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              reservedSize: 44,
              interval: (maxY - minY) / 4,
              getTitlesWidget: (v, meta) => Text(fmtNum(v), style: labelStyle),
            ),
          ),
          bottomTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              reservedSize: 32,
              interval: 1,
              getTitlesWidget: (v, meta) {
                final i = v.toInt();
                if (v != i.toDouble() || i < 0 || i >= n || i % step != 0) return const SizedBox.shrink();
                return Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(labels[i], style: labelStyle),
                );
              },
            ),
          ),
        ),
        lineBarsData: [
          LineChartBarData(
            spots: [for (var i = 0; i < n; i++) FlSpot(i.toDouble(), values[i])],
            color: Colors.teal,
            barWidth: 3,
            dotData: const FlDotData(show: true),
          ),
        ],
      ),
    );
  }
}
