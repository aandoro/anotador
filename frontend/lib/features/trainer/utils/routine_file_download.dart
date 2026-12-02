import 'dart:typed_data';

import 'routine_file_download_stub.dart'
    if (dart.library.html) 'routine_file_download_web.dart' as platform;

Future<void> saveRoutineFile(Uint8List bytes, String filename) =>
    platform.saveRoutineFile(bytes, filename);
