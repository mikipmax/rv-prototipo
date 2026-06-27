"""Screening orchestrator (SIMULADO): rank the cartridge matrix and say what to measure.

Reads `experiments/cartridge_matrix.csv` and the approved protocol, runs the Monte-Carlo
engine over every variant × screening environment, ranks variants by their worst-environment
probability of meeting all criteria, and writes a stamped report + CSV. Never feeds the gate.
"""

import csv
from pathlib import Path

from hme_bench.protocol import load_protocol
from hme_sim import SIMULATED_STAMP
from hme_sim import montecarlo as mc

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MATRIX = ROOT / "experiments/cartridge_matrix.csv"
DEFAULT_PROTOCOL = ROOT / "configs/bench_protocol.json"
DEFAULT_OUTPUT_DIR = ROOT / "simulation"
SCREEN_ENVIRONMENTS = ("ac_22", "ac_16", "cold_6")

_METRIC_SCALE = {
    "humidity_gain_mg_l": 5.0, "inspired_temp_c": 10.0,
    "pressure_drop_pa_30": 100.0, "pressure_drop_pa_60": 200.0,
    "inspired_co2_percent": 1.0, "dead_space_ml": 50.0,
}


def load_variants(matrix_path):
    with Path(matrix_path).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [
        mc.Variant(
            variant_id=row["variant_id"], medium=row["medium"],
            thickness_mm=float(row["thickness_mm"]),
            frontal_area_cm2=float(row["frontal_area_cm2"]),
        )
        for row in rows
    ]


def build_criteria(protocol):
    limits = protocol.limits
    return mc.Criteria(
        min_humidity_gain_mg_l=limits.humidity_gain_mg_l,
        max_pressure_pa_at_30_lpm=limits.max_pressure_pa_at_30_lpm,
        max_pressure_pa_at_60_lpm=limits.max_pressure_pa_at_60_lpm,
        max_co2_percent=limits.max_co2_percent,
        max_dead_space_ml=limits.max_dead_space_ml,
    )


def build_environments(protocol):
    by_id = {environment.id: environment for environment in protocol.environments}
    # Conservative inlet: use the most humid bound (rh_max) -> least humidity gain.
    return [
        mc.Environment(
            id=environment_id, temp_c=by_id[environment_id].temp_c,
            inlet_rh_percent=by_id[environment_id].rh_max_percent,
            min_inspired_temp_c=by_id[environment_id].min_inspired_temp_c,
        )
        for environment_id in SCREEN_ENVIRONMENTS
    ]


def screen(matrix_path=DEFAULT_MATRIX, protocol_path=DEFAULT_PROTOCOL, samples=2000, seed=2026):
    protocol = load_protocol(Path(protocol_path))
    criteria = build_criteria(protocol)
    environments = build_environments(protocol)
    results = []
    for variant in load_variants(matrix_path):
        for environment in environments:
            results.append(mc.run_variant(variant, environment, criteria, samples, seed))
    return results


def rank(results):
    grouped = {}
    for result in results:
        grouped.setdefault(result.variant_id, []).append(result)
    entries = []
    for variant_id, group in grouped.items():
        per_env = {result.environment_id: result.p_pass for result in group}
        robustnesses = [result.robustness for result in group]
        worst = min(group, key=lambda result: result.robustness)
        entries.append({
            "variant_id": variant_id, "medium": group[0].medium,
            "thickness_mm": group[0].thickness_mm,
            "frontal_area_cm2": group[0].frontal_area_cm2,
            "min_p_pass": min(per_env.values()),
            "mean_p_pass": sum(per_env.values()) / len(per_env),
            "min_robustness": min(robustnesses),
            "mean_robustness": sum(robustnesses) / len(robustnesses),
            "worst_environment": worst.environment_id,
            "binding_constraint": worst.binding_constraint,
            "per_env": per_env,
        })
    entries.sort(key=lambda entry: (entry["min_robustness"], entry["mean_robustness"]), reverse=True)
    return entries


def sensitivity_ranking(results):
    """Rank properties by normalised one-at-a-time swing across all results."""
    scores = {name: 0.0 for name in mc.PROPERTY_NAMES}
    for result in results:
        swings = mc.tornado_swings(result)
        for name in mc.PROPERTY_NAMES:
            scores[name] += sum(swings[name][metric] / _METRIC_SCALE[metric] for metric in mc.METRIC_NAMES)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


def write_report(report_path, csv_path, ranking, results, *, samples, seed, git_commit="desconocido", criteria=None):
    csv_lines = [
        f"# {SIMULATED_STAMP}",
        "variant_id,environment_id,medium,thickness_mm,frontal_area_cm2,p_pass,"
        "humidity_p5,humidity_p50,humidity_p95,inspired_temp_p50,dp30_p50,dp60_p50,co2_p50",
    ]
    for result in results:
        bands = result.bands
        csv_lines.append(",".join(str(value) for value in [
            result.variant_id, result.environment_id, result.medium,
            result.thickness_mm, result.frontal_area_cm2, result.p_pass,
            bands["humidity_gain_mg_l"][0], bands["humidity_gain_mg_l"][1], bands["humidity_gain_mg_l"][2],
            bands["inspired_temp_c"][1], bands["pressure_drop_pa_30"][1],
            bands["pressure_drop_pa_60"][1], bands["inspired_co2_percent"][1],
        ]))
    Path(csv_path).write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    apparatus = results[0].bands
    dead_limit = f" (límite < {criteria.max_dead_space_ml:g} mL)" if criteria else ""
    co2_limit = f" (límite < {criteria.max_co2_percent:g} %)" if criteria else ""

    sensitivity = sensitivity_ranking(results)
    top_property = sensitivity[0][0]
    lines = [
        "# Tamiz de diseño de cartuchos HME (SIMULADO)",
        "",
        f"> {SIMULATED_STAMP}",
        "",
        f"- Muestras Monte-Carlo por variante×ambiente: {samples}",
        f"- Semilla: {seed}",
        f"- Commit: `{git_commit}`",
        f"- Propiedades: {mc.medium_properties('cellulose').thermal_transfer.source}",
        "- Ambientes tamizados: ac_22, ac_16, cold_6 (inlet conservador = rh_max).",
        "",
        "## Ranking por margen de robustez al peor ambiente",
        "Ordenado por el margen normalizado más ajustado a cualquier criterio (banda "
        "conservadora) en el peor ambiente. Mayor margen = cumple con más holgura. La columna "
        "P(peor amb.) es la probabilidad de cumplir TODOS los criterios; satura en 1.00 cuando "
        "el diseño pasa cómodo, por eso el orden lo fija la robustez, no P.",
        "| # | variante | medio | espesor mm | área cm² | robustez (peor) | peor amb. | limita | P(peor amb.) |",
        "| - | - | - | - | - | - | - | - | - |",
    ]
    for position, entry in enumerate(ranking, start=1):
        lines.append(
            f"| {position} | {entry['variant_id']} | {entry['medium']} | "
            f"{entry['thickness_mm']:g} | {entry['frontal_area_cm2']:g} | "
            f"{entry['min_robustness']:+.2f} | {entry['worst_environment']} | "
            f"{entry['binding_constraint']} | {entry['min_p_pass']:.2f} |"
        )
    lines += [
        "",
        "## Chequeo de armazón (independiente de la variante)",
        f"- Espacio muerto p95: {apparatus['dead_space_ml'][2]:.1f} mL{dead_limit}",
        f"- CO₂ inspirado p95: {apparatus['inspired_co2_percent'][2]:.3f} %{co2_limit}",
        "Dependen de la geometría del armazón, no del medio: se evalúan una vez para el aparato.",
        "",
        "## Sensibilidad: qué medir primero en el laboratorio",
        "Propiedades ordenadas por cuánto mueven los resultados (swing normalizado, "
        "one-at-a-time). La de arriba es la que más conviene medir primero para reducir incertidumbre.",
        "",
        "| # | propiedad | influencia (u.a.) |",
        "| - | - | - |",
    ]
    for position, (name, score) in enumerate(sensitivity, start=1):
        lines.append(f"| {position} | {name} | {score:.3f} |")
    lines += [
        "",
        f"**Qué medir primero:** `{top_property}`.",
        "",
        "## Alcance y advertencia",
        "- Las propiedades de los medios son estimaciones de literatura con rangos amplios, "
        "no mediciones; los números son para **priorizar qué prototipar**, no para predecir desempeño real.",
        "- La **retención a 4 h** NO está modelada (requiere dinámica de saturación/condensación → "
        "banco físico). Este tamiz cubre solo el desempeño por respiración en estado estable.",
        "- SIMULADO: no alimenta el gate de aceptación ni sustituye el ensayo físico. NO USAR EN HUMANOS.",
        "",
    ]
    Path(report_path).write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Tamiz de diseño HME (SIMULADO)")
    parser.add_argument("--matrix", default=str(DEFAULT_MATRIX))
    parser.add_argument("--protocol", default=str(DEFAULT_PROTOCOL))
    parser.add_argument("--samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", default=str(DEFAULT_OUTPUT_DIR))
    args = parser.parse_args(argv)

    results = screen(args.matrix, args.protocol, samples=args.samples, seed=args.seed)
    ranking = rank(results)
    criteria = build_criteria(load_protocol(Path(args.protocol)))
    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "cartridge-screening-SIMULADO.md"
    csv_path = output_dir / "cartridge-screening-SIMULADO.csv"
    write_report(report_path, csv_path, ranking, results, samples=args.samples, seed=args.seed, criteria=criteria)
    print(f"SIMULADO — escrito {report_path} y {csv_path}")
    print("Top 3:", ", ".join(f"{e['variant_id']}({e['min_p_pass']:.2f})" for e in ranking[:3]))


if __name__ == "__main__":
    main()
