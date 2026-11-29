import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/router/app_router.dart';
import 'package:htrack26/core/theme/app_theme.dart';

class Htrack26App extends StatelessWidget {
  const Htrack26App({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'Htrack26',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light,
      routerConfig: appRouter,
    );
  }
}
