/// Small display helpers shared by the doctor portal and sharing screens.
class Fmt {
  Fmt._();

  static const _months = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
  ];

  static DateTime? parse(Object? value) =>
      value == null ? null : DateTime.tryParse('$value')?.toLocal();

  /// "12 Oct 2026"
  static String date(Object? value) {
    final d = parse(value);
    return d == null ? '-' : '${d.day} ${_months[d.month - 1]} ${d.year}';
  }

  /// "12 Oct 2026, 10:42"
  static String dateTime(Object? value) {
    final d = parse(value);
    if (d == null) return '-';
    final hh = d.hour.toString().padLeft(2, '0');
    final mm = d.minute.toString().padLeft(2, '0');
    return '${date(value)}, $hh:$mm';
  }

  static const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  /// "Tue 1 Dec, 09:00" (in this device's time zone)
  static String weekdayTime(Object? value) {
    final d = parse(value);
    if (d == null) return '-';
    final hh = d.hour.toString().padLeft(2, '0');
    final mm = d.minute.toString().padLeft(2, '0');
    return '${_weekdays[d.weekday - 1]} ${d.day} ${_months[d.month - 1]}, $hh:$mm';
  }

  /// "ends in 6 days", "ends tomorrow", "ends today", "ended"
  static String endsIn(Object? value) {
    final d = parse(value);
    if (d == null) return '';
    final left = d.difference(DateTime.now());
    if (left.isNegative) return 'ended';
    if (left.inHours < 24) return 'ends today';
    if (left.inDays < 2) return 'ends tomorrow';
    return 'ends in ${left.inDays} days';
  }

  /// "108 mg/dL" without a pointless ".0"
  static String value(Object? value, [Object? unit]) {
    final n = value is num ? value : num.tryParse('$value');
    final text = n == null
        ? '$value'
        : (n == n.roundToDouble() ? n.toInt().toString() : n.toString());
    return unit == null ? text : '$text $unit';
  }

  static String doctorName(Object? doctor) {
    if (doctor is! Map) return 'A doctor';
    final name = '${doctor['full_name'] ?? ''}'.trim();
    if (name.isEmpty) return 'A doctor';
    return name.toLowerCase().startsWith('dr') ? name : 'Dr. $name';
  }

  static String initials(Object? name) {
    final parts = '$name'
        .replaceFirst(RegExp(r'^dr\.?\s*', caseSensitive: false), '')
        .split(RegExp(r'\s+'))
        .where((p) => p.isNotEmpty)
        .toList();
    if (parts.isEmpty) return '?';
    final first = parts.first[0];
    final last = parts.length > 1 ? parts.last[0] : '';
    return (first + last).toUpperCase();
  }

  static String errorText(Object error) =>
      error.toString().replaceFirst('Exception: ', '');
}
