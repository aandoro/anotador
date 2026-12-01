import 'dart:async';

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../../core/constants/app_colors.dart';
import '../../data/datasources/sponsor_remote_data_source.dart';
import '../../domain/entities/sponsor.dart';

class SponsorCardLoader extends StatefulWidget {
  final SponsorRemoteDataSource dataSource;

  const SponsorCardLoader({
    super.key,
    required this.dataSource,
  });

  @override
  State<SponsorCardLoader> createState() => _SponsorCardLoaderState();
}

class _SponsorCardLoaderState extends State<SponsorCardLoader> {
  late final Future<Sponsor?> _sponsorFuture;

  @override
  void initState() {
    super.initState();
    _sponsorFuture = widget.dataSource.fetchActiveSponsor();
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Sponsor?>(
      future: _sponsorFuture,
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          debugPrint('No se pudo cargar el sponsor: ${snapshot.error}');
          return const SizedBox.shrink();
        }
        final sponsor = snapshot.data;
        if (snapshot.connectionState != ConnectionState.done ||
            sponsor == null ||
            !sponsor.isActive) {
          return const SizedBox.shrink();
        }
        return Padding(
          padding: const EdgeInsets.only(top: 16),
          child: SponsorCard(sponsor: sponsor, dataSource: widget.dataSource),
        );
      },
    );
  }
}

class SponsorCard extends StatelessWidget {
  final Sponsor sponsor;
  final SponsorRemoteDataSource dataSource;

  const SponsorCard({
    super.key,
    required this.sponsor,
    required this.dataSource,
  });

  Future<void> _handleTap() async {
    unawaited(
      dataSource.registerClick(sponsor.id).catchError((Object error) {
        debugPrint('No se pudo registrar el clic del sponsor: $error');
      }),
    );

    final targetUri = Uri.tryParse(sponsor.targetUrl);
    if (targetUri == null ||
        !{'http', 'https'}.contains(targetUri.scheme) ||
        targetUri.host.isEmpty) {
      debugPrint('URL de destino del sponsor inválida');
      return;
    }

    try {
      final launched = await launchUrl(
        targetUri,
        mode: LaunchMode.externalApplication,
      );
      if (!launched) {
        debugPrint('No se pudo abrir el sitio del sponsor');
      }
    } catch (error) {
      debugPrint('No se pudo abrir el sitio del sponsor: $error');
    }
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    const borderRadius = BorderRadius.all(Radius.circular(16));

    return SizedBox(
      height: 80,
      child: Card(
        margin: EdgeInsets.zero,
        elevation: 1,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
          borderRadius: borderRadius,
          side: const BorderSide(color: AppColors.cardBorder),
        ),
        child: InkWell(
          onTap: _handleTap,
          borderRadius: borderRadius,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Row(
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Image.network(
                    sponsor.imageUrl,
                    width: 56,
                    height: 56,
                    fit: BoxFit.cover,
                    loadingBuilder: (context, child, progress) {
                      if (progress == null) return child;
                      return _imageFallback(loading: true);
                    },
                    errorBuilder: (context, error, stackTrace) =>
                        _imageFallback(),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Partner',
                        style: textTheme.labelSmall?.copyWith(
                          color: AppColors.textSecondary,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 1),
                      Text(
                        sponsor.name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: textTheme.titleSmall?.copyWith(
                          color: AppColors.textPrimary,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      if (sponsor.tagline?.isNotEmpty == true)
                        Text(
                          sponsor.tagline!,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: textTheme.bodySmall?.copyWith(
                            color: AppColors.textSecondary,
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                const Icon(
                  Icons.open_in_new,
                  size: 18,
                  color: AppColors.textSecondary,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _imageFallback({bool loading = false}) {
    return Container(
      width: 56,
      height: 56,
      color: AppColors.background,
      alignment: Alignment.center,
      child: loading
          ? const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : const Icon(Icons.storefront_outlined, color: AppColors.textSecondary),
    );
  }
}
