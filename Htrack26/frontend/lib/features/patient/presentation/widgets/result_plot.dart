import 'package:material_ui/material_ui.dart';

/// Simple line chart used to plot a series of diagnostic test values.
class ResultPlot extends CustomPainter {
  final List<double> values;
  ResultPlot(this.values);
  @override
  void paint(Canvas canvas, Size size) {
    if (values.isEmpty) return;
    final min = values.reduce((a,b) => a < b ? a : b);
    final max = values.reduce((a,b) => a > b ? a : b);
    final paint = Paint()..color = Colors.teal..strokeWidth = 2;
    Offset? previous;
    for (var i=0; i<values.length; i++) {
      final point = Offset(8 + (size.width-16) * (values.length == 1 ? 0.5 : i/(values.length-1)), 8 + (size.height-16) * (max == min ? 0.5 : (max-values[i])/(max-min)));
      if (previous != null) canvas.drawLine(previous, point, paint);
      canvas.drawCircle(point, 4, paint); previous = point;
    }
  }
  @override
  bool shouldRepaint(covariant ResultPlot oldDelegate) => true;
}
