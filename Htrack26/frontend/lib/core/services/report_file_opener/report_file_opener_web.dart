// ignore_for_file: deprecated_member_use, avoid_web_libraries_in_flutter

import 'dart:html' as html;
import 'dart:typed_data';

Future<void> openReportFile({
  required Future<Uint8List> Function() loadBytes,
  required String fileName,
  required String mimeType,
}) async {
  // Open the tab before awaiting, otherwise browsers treat it as a popup and block it.
  final tab = html.window.open('about:blank', '_blank');

  try {
    final bytes = await loadBytes();
    final url = html.Url.createObjectUrlFromBlob(html.Blob([bytes], mimeType));
    tab.location.href = url;

    Future<void>.delayed(const Duration(minutes: 5), () {
      html.Url.revokeObjectUrl(url);
    });
  } catch (_) {
    tab.close();
    rethrow;
  }
}
