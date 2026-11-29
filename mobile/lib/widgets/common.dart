import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../theme.dart';
import 'motion.dart';

// Mobile counterparts of frontend/src/components/ui/primitives.tsx.

String errorMessage(Object? error) => error is ApiException ? error.message : 'Something went wrong.';

/// A page section: a top hairline, an optional small-caps title with a
/// trailing action, then the content. Quiet Ledger uses rules, not cards.
class SectionCard extends StatelessWidget {
  const SectionCard({super.key, this.title, this.action, required this.child, this.padding = const EdgeInsets.only(top: 18, bottom: 22)});

  final String? title;
  final Widget? action;
  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    final p = context.palette;
    return Container(
      decoration: BoxDecoration(
        border: Border(top: BorderSide(color: p.border)),
      ),
      padding: padding,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (title != null || action != null) ...[
            Row(
              children: [
                if (title != null) Expanded(child: Text(title!.toUpperCase(), style: labelCaps(p))),
                ?action,
              ],
            ),
            const SizedBox(height: 14),
          ],
          child,
        ],
      ),
    );
  }
}

/// Section heading used between cards on long scrolling pages.
class SectionHeader extends StatelessWidget {
  const SectionHeader(this.title, {super.key, this.action, this.subtitle});

  final String title;
  final String? subtitle;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 24, bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
                if (subtitle != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(subtitle!, style: TextStyle(fontSize: 12.5, color: context.palette.mutedForeground)),
                  ),
              ],
            ),
          ),
          ?action,
        ],
      ),
    );
  }
}

class ErrorNote extends StatelessWidget {
  const ErrorNote(this.message, {super.key, this.onRetry});

  final String? message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    if (message == null) return const SizedBox.shrink();
    final p = context.palette;
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 8),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(color: p.lossSoft, borderRadius: BorderRadius.circular(10)),
      child: Row(
        children: [
          Icon(Icons.error_outline, size: 18, color: p.loss),
          const SizedBox(width: 8),
          Expanded(
            child: Text(message!, style: TextStyle(color: p.loss, fontSize: 13)),
          ),
          if (onRetry != null)
            TextButton(
              onPressed: onRetry,
              style: TextButton.styleFrom(foregroundColor: p.loss),
              child: const Text('Retry'),
            ),
        ],
      ),
    );
  }
}

class Notice extends StatelessWidget {
  const Notice(this.message, {super.key, this.tone = NoticeTone.brand, this.icon});

  final String message;
  final NoticeTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final p = context.palette;
    final (fg, bg) = switch (tone) {
      NoticeTone.brand => (p.foreground, p.brandSoft),
      NoticeTone.hold => (p.hold, p.holdSoft),
      NoticeTone.gain => (p.gain, p.gainSoft),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(14)),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (icon != null) ...[Icon(icon, size: 18, color: tone == NoticeTone.brand ? p.brand : fg), const SizedBox(width: 10)],
          Expanded(
            child: Text(message, style: TextStyle(color: fg, fontSize: 13, height: 1.35)),
          ),
        ],
      ),
    );
  }
}

enum NoticeTone { brand, hold, gain }

class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.title, this.message, this.icon = Icons.inbox_outlined});

  final String title;
  final String? message;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final p = context.palette;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 12),
      child: Column(
        children: [
          Icon(icon, size: 36, color: p.mutedForeground),
          const SizedBox(height: 8),
          Text(
            title,
            textAlign: TextAlign.center,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          if (message != null) ...[
            const SizedBox(height: 4),
            Text(
              message!,
              textAlign: TextAlign.center,
              style: TextStyle(color: p.mutedForeground, fontSize: 13),
            ),
          ],
        ],
      ),
    );
  }
}

/// Grey placeholder block shown while data loads.
class Skeleton extends StatelessWidget {
  const Skeleton({super.key, this.height = 16, this.width, this.radius = 10});

  final double height;
  final double? width;
  final double radius;

  @override
  Widget build(BuildContext context) {
    return Shimmer(
      child: Container(
        height: height,
        width: width,
        decoration: BoxDecoration(color: context.palette.surfaceMuted, borderRadius: BorderRadius.circular(radius)),
      ),
    );
  }
}

class SkeletonList extends StatelessWidget {
  const SkeletonList({super.key, this.count = 5, this.height = 48});

  final int count;
  final double height;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        for (var i = 0; i < count; i++)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Skeleton(height: height),
          ),
      ],
    );
  }
}

/// Renders a [Future] with a skeleton while loading and an error note with retry.
class AsyncView<T> extends StatelessWidget {
  const AsyncView({super.key, required this.future, required this.builder, this.loading, this.onRetry});

  final Future<T>? future;
  final Widget Function(BuildContext context, T data) builder;
  final Widget? loading;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<T>(
      future: future,
      builder: (context, snapshot) {
        if (snapshot.hasError) return ErrorNote(errorMessage(snapshot.error), onRetry: onRetry);
        if (!snapshot.hasData) return loading ?? const SkeletonList();
        return builder(context, snapshot.data as T);
      },
    );
  }
}

/// Like [AsyncView], but shows [saved] (the copy kept on the device) straight
/// away while [fresh] loads, with a quiet "Updating…" line. If the refresh
/// fails the saved copy stays, with a note and a retry; without a saved copy it
/// behaves exactly like [AsyncView].
class CachedView<T> extends StatelessWidget {
  const CachedView({super.key, required this.saved, required this.fresh, required this.builder, this.loading, this.onRetry});

  final Future<T?> saved;
  final Future<T> fresh;
  final Widget Function(BuildContext context, T data) builder;
  final Widget? loading;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<T>(
      future: fresh,
      builder: (context, freshSnap) {
        if (freshSnap.hasData) return builder(context, freshSnap.data as T);
        return FutureBuilder<T?>(
          future: saved,
          builder: (context, savedSnap) {
            final copy = savedSnap.data;
            if (copy == null) {
              if (freshSnap.hasError) return ErrorNote(errorMessage(freshSnap.error), onRetry: onRetry);
              if (savedSnap.connectionState != ConnectionState.done || freshSnap.connectionState != ConnectionState.done) {
                return loading ?? const SkeletonList();
              }
            }
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _SavedCopyNote(failed: freshSnap.hasError, onRetry: onRetry),
                if (copy != null) builder(context, copy),
              ],
            );
          },
        );
      },
    );
  }
}

class _SavedCopyNote extends StatelessWidget {
  const _SavedCopyNote({required this.failed, this.onRetry});

  final bool failed;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final p = context.palette;
    final style = TextStyle(fontSize: 12, color: p.mutedForeground);
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        children: [
          if (failed)
            Icon(Icons.cloud_off_rounded, size: 14, color: p.mutedForeground)
          else
            SizedBox(width: 12, height: 12, child: CircularProgressIndicator(strokeWidth: 1.6, color: p.mutedForeground)),
          const SizedBox(width: 8),
          Expanded(child: Text(failed ? 'Couldn’t refresh · showing saved data' : 'Updating…', style: style)),
          if (failed && onRetry != null)
            TextButton(
              onPressed: onRetry,
              style: TextButton.styleFrom(visualDensity: VisualDensity.compact, foregroundColor: p.foreground),
              child: const Text('Retry'),
            ),
        ],
      ),
    );
  }
}

/// Label above a form control.
class LabeledField extends StatelessWidget {
  const LabeledField({super.key, required this.label, required this.child, this.hint});

  final String label;
  final String? hint;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w500)),
        const SizedBox(height: 6),
        child,
        if (hint != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(hint!, style: TextStyle(fontSize: 12, color: context.palette.mutedForeground)),
          ),
      ],
    );
  }
}

/// Label/value pair for statistic grids.
class Stat extends StatelessWidget {
  const Stat({super.key, required this.label, required this.value, this.valueColor});

  final String label;
  final String value;
  final Color? valueColor;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 12, color: context.palette.mutedForeground)),
        const SizedBox(height: 2),
        Text(
          value,
          style: TextStyle(fontWeight: FontWeight.w600, color: valueColor, fontFeatures: const [FontFeature.tabularFigures()]),
        ),
      ],
    );
  }
}

/// Wraps [children] into a two-column grid.
class TwoColumnGrid extends StatelessWidget {
  const TwoColumnGrid({super.key, required this.children, this.spacing = 14});

  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = (constraints.maxWidth - spacing) / 2;
        return Wrap(
          spacing: spacing,
          runSpacing: spacing,
          children: [for (final child in children) SizedBox(width: width, child: child)],
        );
      },
    );
  }
}

/// Compact segmented control used for tabs inside cards.
class Segmented<T> extends StatelessWidget {
  const Segmented({super.key, required this.value, required this.options, required this.onChanged});

  final T value;
  final List<(T, String)> options;
  final ValueChanged<T> onChanged;

  @override
  Widget build(BuildContext context) {
    final p = context.palette;
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(color: p.surfaceMuted, borderRadius: BorderRadius.circular(999)),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final (option, label) in options)
              GestureDetector(
                onTap: () {
                  if (option != value) Haptics.tick();
                  onChanged(option);
                },
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 160),
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                  decoration: BoxDecoration(color: option == value ? p.ink : Colors.transparent, borderRadius: BorderRadius.circular(999)),
                  child: Text(
                    label,
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w700,
                      color: option == value ? p.inkForeground : p.mutedForeground,
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Primary button that shows a spinner while [busy].
class BusyButton extends StatelessWidget {
  const BusyButton({super.key, required this.label, required this.onPressed, this.busy = false, this.busyLabel, this.icon});

  final String label;
  final String? busyLabel;
  final VoidCallback? onPressed;
  final bool busy;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      onPressed: busy || onPressed == null
          ? null
          : () {
              Haptics.tap();
              onPressed!();
            },
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (busy)
            SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: brandForest))
          else if (icon != null)
            Icon(icon, size: 18),
          if (busy || icon != null) const SizedBox(width: 10),
          Flexible(child: Text(busy ? (busyLabel ?? label) : label, overflow: TextOverflow.ellipsis)),
        ],
      ),
    );
  }
}

void showSnack(BuildContext context, String message, {bool error = false}) {
  final p = context.palette;
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message), backgroundColor: error ? p.loss : null));
}
