/// Opens a downloaded medical report with the platform's viewer.
///
/// Web:     opens the file in a new browser tab.
/// Android: saves it to a temp file and opens it with an installed app.
///
/// Usage:
///   await openReportFile(loadBytes: ..., fileName: 'scan.pdf', mimeType: 'application/pdf');
library;

export 'report_file_opener_io.dart'
    if (dart.library.html) 'report_file_opener_web.dart';
