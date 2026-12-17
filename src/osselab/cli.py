"""Command line: ``osselab validate|build|obs-seq|run|plot|animate CONFIG``."""

from __future__ import annotations

import argparse
import logging
import sys

from .io.config import load_config


def _summary(network) -> str:
    s = network.summary()
    lines = [(f"{len(network)} observations from {len(getattr(network, 'platforms', []))} "
              f"platform(s), {network.window.start} to {network.window.end}")]
    lines += [f"  {r.platform_type:<20} {r.type:<30} {r.n_obs:>9}" for r in s.itertuples()]
    return "\n".join(lines)


def _cmd_validate(args) -> int:
    cfg = load_config(args.config)
    print(_summary(cfg.network))
    if cfg.dart is not None:
        from .run import ObsKindError, verify_obs_kinds

        nml = cfg.dart.pmo_run_dir / "input.nml"
        if cfg.dart.check_obs_kinds and nml.exists():
            try:
                verify_obs_kinds(cfg.network.obs_types(), nml)
            except ObsKindError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            print(f"all obs types are listed in {nml}")
        elif not nml.exists():
            print(f"warning: {nml} not found", file=sys.stderr)
    return 0


def _cmd_build(args) -> int:
    cfg = load_config(args.config)
    cfg.network.save(args.output)
    print(_summary(cfg.network))
    print(f"wrote {args.output}")
    return 0


def _cmd_obs_seq(args) -> int:
    cfg = load_config(args.config)
    cfg.network.write_obs_seq(args.output)
    print(_summary(cfg.network))
    print(f"wrote {args.output}")
    return 0


def _cmd_run(args) -> int:
    cfg = load_config(args.config)
    overrides = {}
    if args.max_workers is not None:
        overrides["max_workers"] = args.max_workers
    print(_summary(cfg.network))
    files = cfg.run(**overrides)
    print(f"wrote {len(files)} obs_seq file(s)")
    for f in files:
        print(f"  {f}")
    return 0


def _cmd_plot(args) -> int:
    import matplotlib

    matplotlib.use("Agg")
    from . import viz

    cfg = load_config(args.config)
    ax = viz.plot_map(cfg.network, dt=args.dt)
    ax.figure.savefig(args.output, dpi=args.dpi, bbox_inches="tight")
    print(f"wrote {args.output}")
    return 0


def _cmd_animate(args) -> int:
    from pathlib import Path

    from . import viz

    cfg = load_config(args.config)
    freq = cfg.dart.assimilation_frequency if cfg.dart is not None else None
    first = cfg.dart.first_analysis if cfg.dart is not None else None
    if args.snap and freq is None:
        raise ValueError("--snap needs a dart: section with assimilation_frequency.")
    kw = {"dt": args.dt, "trail": args.trail, "assimilation_frequency": freq,
          "first_analysis": first, "snap_to_windows": args.snap}
    if Path(args.output).suffix.lower() == ".html":
        viz.animate_html(cfg.network, args.output, **kw)
    else:
        import matplotlib

        matplotlib.use("Agg")
        viz.save_animation(viz.animate(cfg.network, **kw), args.output, fps=args.fps)
    print(f"wrote {args.output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="osselab", description="Build synthetic observing networks for OSSEs."
    )
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="log progress, including how far observation times move")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="load a config, print the network summary, "
                                        "check obs types against obs_kind_nml")
    p.add_argument("config")
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser("build", help="generate the network and save its table")
    p.add_argument("config")
    p.add_argument("-o", "--output", required=True, help="output table: .csv, .nc or .parquet")
    p.set_defaults(func=_cmd_build)

    p = sub.add_parser("obs-seq", help="write the whole network to one DART obs_seq file")
    p.add_argument("config")
    p.add_argument("-o", "--output", required=True, help="output obs_seq file")
    p.set_defaults(func=_cmd_obs_seq)

    p = sub.add_parser("run", help="run the network through perfect_model_obs "
                                   "(needs a dart: section and dartobsgen)")
    p.add_argument("config")
    p.add_argument("-j", "--max-workers", type=int, default=None,
                   help="parallel windows (overrides the config)")
    p.set_defaults(func=_cmd_run)

    p = sub.add_parser("plot", help="map of platform tracks and observations (needs matplotlib)")
    p.add_argument("config")
    p.add_argument("-o", "--output", required=True, help="image file, e.g. map.png")
    p.add_argument("--dt", default="1h", help="track resolution (default 1h)")
    p.add_argument("--dpi", type=int, default=120)
    p.set_defaults(func=_cmd_plot)

    p = sub.add_parser("animate", help="animate the network: .gif, .mp4 (needs ffmpeg), "
                                       "or .html (interactive, needs plotly)")
    p.add_argument("config")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--dt", default="6h", help="time between frames (default 6h)")
    p.add_argument("--trail", default="2D", help="trail length (default 2D)")
    p.add_argument("--fps", type=int, default=8, help="frames per second (default 8)")
    p.add_argument("--snap", action="store_true",
                   help="show observations at their window's analysis time, as DART gets them")
    p.set_defaults(func=_cmd_animate)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, ImportError, RuntimeError) as exc:
        # ConfigError and ObsKindError are ValueErrors; RuntimeError: no ffmpeg.
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
