"""Offline, predeclared comparison of rainfall-only and compound flood rules.

This evaluates binary rule hits against externally labelled cases. It does not
fit thresholds, train a model, estimate probabilities, or issue warnings.
Thresholds must be fixed before evaluation and their provenance supplied.
"""
from __future__ import annotations

from math import isfinite
from datetime import datetime, timezone


def _finite(value, name):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be finite numeric data") from None
    if not isfinite(result):
        raise ValueError(f"{name} must be finite numeric data")
    return result


def _metrics(predictions, labels):
    tp = sum(p and y for p, y in zip(predictions, labels))
    fp = sum(p and not y for p, y in zip(predictions, labels))
    tn = sum(not p and not y for p, y in zip(predictions, labels))
    fn = sum(not p and y for p, y in zip(predictions, labels))
    n = len(labels)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    specificity = tn / (tn + fp) if tn + fp else None
    false_alarm_ratio = fp / (tp + fp) if tp + fp else None
    csi = tp / (tp + fp + fn) if tp + fp + fn else None
    f1 = (2 * precision * recall / (precision + recall)
          if precision is not None and recall is not None and precision + recall else None)
    return {
        "sample_count": n, "event_samples": tp + fn,
        "non_event_samples": tn + fp, "true_positive": tp,
        "false_positive": fp, "true_negative": tn, "false_negative": fn,
        "precision": precision, "recall": recall, "specificity": specificity,
        "false_alarm_ratio": false_alarm_ratio,
        "critical_success_index": csi, "f1": f1,
    }


def _event_metrics(predictions, labels, episode_ids):
    """Aggregate rows into independent labelled episodes before scoring."""
    episodes = {}
    for prediction, label, episode_id in zip(predictions, labels, episode_ids):
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise ValueError("episode_ids must contain non-empty strings")
        key = episode_id.strip()
        if key not in episodes:
            episodes[key] = {"label": label, "any_prediction": bool(prediction), "row_count": 1}
        else:
            if episodes[key]["label"] is not label:
                raise ValueError("all rows in an episode must have the same event label")
            episodes[key]["any_prediction"] = episodes[key]["any_prediction"] or bool(prediction)
            episodes[key]["row_count"] += 1
    episode_predictions = [item["any_prediction"] for item in episodes.values()]
    episode_labels = [item["label"] for item in episodes.values()]
    result = _metrics(episode_predictions, episode_labels)
    result["episode_count"] = len(episodes)
    result["multirow_episode_count"] = sum(item["row_count"] > 1 for item in episodes.values())
    result["aggregation"] = "ANY_PREDICTION_WITHIN_LABELLED_EPISODE"
    return result


def evaluate_flash_flood_rules(
    samples, event_labels, *, rainfall_threshold_mm, supporting_thresholds,
    minimum_supporting_signals=1, threshold_provenance, episode_ids=None,
):
    """Compare fixed rainfall-only and compound rules on identical samples.

    Each sample requires rainfall_window_mm. Labels are booleans aligned by
    row and must represent one consistent event/lead-time target.
    Supporting rules map feature names to {direction, value}.
    Missing secondary features do not count as hits.
    """
    if not isinstance(samples, (list, tuple)) or not samples:
        raise ValueError("samples must be a non-empty list or tuple")
    if not isinstance(event_labels, (list, tuple)) or len(event_labels) != len(samples):
        raise ValueError("event_labels must align one-to-one with samples")
    if any(type(label) is not bool for label in event_labels):
        raise ValueError("event_labels must contain booleans only")
    if not isinstance(supporting_thresholds, dict) or not supporting_thresholds:
        raise ValueError("supporting_thresholds must be a non-empty mapping")
    if not isinstance(threshold_provenance, str) or not threshold_provenance.strip():
        raise ValueError("threshold_provenance is required")
    if isinstance(minimum_supporting_signals, bool) or not isinstance(minimum_supporting_signals, int):
        raise ValueError("minimum_supporting_signals must be an integer")
    if not 1 <= minimum_supporting_signals <= len(supporting_thresholds):
        raise ValueError("minimum_supporting_signals outside available signal count")
    rain_limit = _finite(rainfall_threshold_mm, "rainfall_threshold_mm")
    rules = {}
    for field, rule in supporting_thresholds.items():
        if not isinstance(field, str) or not field or not isinstance(rule, dict):
            raise ValueError("each supporting rule must map a field to a rule")
        direction = rule.get("direction")
        if direction not in ("above", "below"):
            raise ValueError(f"invalid direction for {field}")
        rules[field] = (direction, _finite(rule.get("value"), f"{field}.value"))
    if episode_ids is not None and (not isinstance(episode_ids, (list, tuple)) or len(episode_ids) != len(samples)):
        raise ValueError("episode_ids must align one-to-one with samples when supplied")
    rainfall_predictions, compound_predictions = [], []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            raise ValueError(f"sample {index} must be a mapping")
        rain = _finite(sample.get("rainfall_window_mm"), f"sample {index} rainfall_window_mm")
        hits = 0
        for field, (direction, limit) in rules.items():
            raw = sample.get(field)
            if raw is None:
                continue
            value = _finite(raw, f"sample {index} {field}")
            if (direction == "above" and value >= limit) or (direction == "below" and value <= limit):
                hits += 1
        rain_hit = rain >= rain_limit
        rainfall_predictions.append(rain_hit)
        compound_predictions.append(rain_hit and hits >= minimum_supporting_signals)
    base, compound = _metrics(rainfall_predictions, list(event_labels)), _metrics(compound_predictions, list(event_labels))
    metric_keys = ("precision", "recall", "specificity", "false_alarm_ratio", "critical_success_index", "f1")
    differences = {}
    for key in metric_keys:
        a, b = compound[key], base[key]
        differences[key] = a - b if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
    result = {
        "status": "HISTORICAL_RULE_COMPARISON_ONLY",
        "rainfall_only": base, "compound": compound,
        "difference_compound_minus_rainfall": differences,
        "configuration": {
            "rainfall_threshold_mm": rain_limit,
            "supporting_thresholds": {k: {"direction": v[0], "value": v[1]} for k, v in rules.items()},
            "minimum_supporting_signals": minimum_supporting_signals,
            "threshold_provenance": threshold_provenance.strip(),
        },
        "limitations": [
            "No threshold fitting or probability calibration is performed.",
            "The evaluator cannot verify thresholds were frozen before label review.",
            "Row-level metrics are not independent-event confidence intervals.",
            "Event definition, lead time, spatial unit and sampling policy must be consistent.",
            "Missing secondary predictors do not count as supporting signals.",
            "This comparison is not an operational warning or forecast.",
        ],
    }
    if episode_ids is not None:
        result["event_level"] = {
            "rainfall_only": _event_metrics(rainfall_predictions, list(event_labels), episode_ids),
            "compound": _event_metrics(compound_predictions, list(event_labels), episode_ids),
            "interpretation": (
                "Each episode contributes one binary outcome. Any rule hit in an episode counts as one detected event or false-alarm episode. "
                "Episode boundaries and labels must be defined independently of model output."
            ),
        }
    return result


def _parse_aware_timestamp(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{name} must be a valid ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include an explicit UTC offset")
    return parsed.astimezone(timezone.utc)


def evaluate_flash_flood_chronological_holdout(
    samples, event_labels, *, rainfall_threshold_mm, supporting_thresholds,
    minimum_supporting_signals=1, threshold_provenance, episode_ids,
    cutoff_timestamp, thresholds_frozen_at,
):
    """Evaluate fixed rules on a strictly later, episode-disjoint holdout.

    Samples require timezone-aware ISO-8601 timestamps. Rows before cutoff
    form development; rows at/after cutoff form holdout. Episodes may not
    cross the cutoff. Thresholds need a declared freeze time no later than
    cutoff. Metadata checks cannot prove labels were not inspected earlier.
    """
    if not isinstance(samples, (list, tuple)) or not samples:
        raise ValueError("samples must be a non-empty list or tuple")
    if not isinstance(event_labels, (list, tuple)) or len(event_labels) != len(samples):
        raise ValueError("event_labels must align one-to-one with samples")
    if not isinstance(episode_ids, (list, tuple)) or len(episode_ids) != len(samples):
        raise ValueError("episode_ids must align one-to-one with samples")
    cutoff = _parse_aware_timestamp(cutoff_timestamp, "cutoff_timestamp")
    frozen = _parse_aware_timestamp(thresholds_frozen_at, "thresholds_frozen_at")
    if frozen > cutoff:
        raise ValueError("thresholds must be frozen no later than the holdout cutoff")
    episode_partition = {}
    development_indices, holdout_indices = [], []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            raise ValueError(f"sample {index} must be a mapping")
        stamp = _parse_aware_timestamp(sample.get("timestamp"), f"sample {index} timestamp")
        episode_id = episode_ids[index]
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise ValueError("episode_ids must contain non-empty strings")
        partition = "development" if stamp < cutoff else "holdout"
        key = episode_id.strip()
        previous = episode_partition.setdefault(key, partition)
        if previous != partition:
            raise ValueError("an episode crosses the chronological holdout cutoff")
        (development_indices if partition == "development" else holdout_indices).append(index)
    if not development_indices or not holdout_indices:
        raise ValueError("both development and chronological holdout periods must contain samples")

    def subset(indices):
        return evaluate_flash_flood_rules(
            [samples[i] for i in indices],
            [event_labels[i] for i in indices],
            rainfall_threshold_mm=rainfall_threshold_mm,
            supporting_thresholds=supporting_thresholds,
            minimum_supporting_signals=minimum_supporting_signals,
            threshold_provenance=threshold_provenance,
            episode_ids=[episode_ids[i] for i in indices],
        )

    development = subset(development_indices)
    holdout = subset(holdout_indices)
    return {
        "status": "CHRONOLOGICAL_HOLDOUT_EVALUATION",
        "development": development,
        "holdout": holdout,
        "partition": {
            "cutoff_utc": cutoff.isoformat(),
            "thresholds_frozen_at_utc": frozen.isoformat(),
            "development_sample_count": len(development_indices),
            "holdout_sample_count": len(holdout_indices),
            "development_episode_count": development["event_level"]["rainfall_only"]["episode_count"],
            "holdout_episode_count": holdout["event_level"]["rainfall_only"]["episode_count"],
            "episodes_disjoint_across_partitions": True,
        },
        "limitations": [
            "The function cannot prove threshold freeze time or that holdout labels were not inspected.",
            "A chronological holdout is not an independent geographic or climatic-region test.",
            "Episode boundaries and labels must be defined independently of predictions.",
            "Results are rule verification, not calibrated probabilities, forecasts or warnings.",
        ],
    }

def evaluate_flash_flood_leave_one_region_out(
    samples, event_labels, *, rainfall_threshold_mm, supporting_thresholds,
    minimum_supporting_signals=1, threshold_provenance, episode_ids, region_ids,
):
    """Run fixed-rule geographic holdouts, holding out each region in turn.

    This is a region-stratified verification protocol, not model training:
    thresholds are supplied unchanged and are never fitted on the development
    regions. Every episode must belong to exactly one region. Each fold reports
    the held-out region and the pooled remaining-region development results.
    """
    if not isinstance(samples, (list, tuple)) or not samples:
        raise ValueError("samples must be a non-empty list or tuple")
    n = len(samples)
    if not isinstance(event_labels, (list, tuple)) or len(event_labels) != n:
        raise ValueError("event_labels must align one-to-one with samples")
    if not isinstance(episode_ids, (list, tuple)) or len(episode_ids) != n:
        raise ValueError("episode_ids must align one-to-one with samples")
    if not isinstance(region_ids, (list, tuple)) or len(region_ids) != n:
        raise ValueError("region_ids must align one-to-one with samples")
    normalized_regions = []
    episode_region = {}
    for index, (episode_id, region_id) in enumerate(zip(episode_ids, region_ids)):
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise ValueError(f"episode_ids[{index}] must be a non-empty string")
        if not isinstance(region_id, str) or not region_id.strip():
            raise ValueError(f"region_ids[{index}] must be a non-empty string")
        episode_key, region_key = episode_id.strip(), region_id.strip()
        previous = episode_region.setdefault(episode_key, region_key)
        if previous != region_key:
            raise ValueError("an episode must not span multiple regions")
        normalized_regions.append(region_key)
    regions = sorted(set(normalized_regions))
    if len(regions) < 2:
        raise ValueError("at least two distinct regions are required")

    folds = []
    for held_out_region in regions:
        holdout_indices = [i for i, region in enumerate(normalized_regions)
                           if region == held_out_region]
        development_indices = [i for i, region in enumerate(normalized_regions)
                               if region != held_out_region]
        def evaluate(indices):
            return evaluate_flash_flood_rules(
                [samples[i] for i in indices],
                [event_labels[i] for i in indices],
                rainfall_threshold_mm=rainfall_threshold_mm,
                supporting_thresholds=supporting_thresholds,
                minimum_supporting_signals=minimum_supporting_signals,
                threshold_provenance=threshold_provenance,
                episode_ids=[episode_ids[i] for i in indices],
            )
        development = evaluate(development_indices)
        holdout = evaluate(holdout_indices)
        folds.append({
            "held_out_region": held_out_region,
            "development_regions": [r for r in regions if r != held_out_region],
            "development": development,
            "holdout": holdout,
            "episode_sets_disjoint": True,
        })
    return {
        "status": "LEAVE_ONE_REGION_OUT_FIXED_RULE_EVALUATION",
        "region_count": len(regions),
        "folds": folds,
        "configuration": {
            "threshold_provenance": threshold_provenance,
            "thresholds_are_fixed_not_fitted": True,
        },
        "limitations": [
            "No model or threshold fitting occurs; this evaluates externally fixed rules only.",
            "Regions must be defined before inspecting outcomes and must represent meaningful independent geographic units.",
            "Episodes must be assigned to one region only; spatially overlapping catchments can violate independence.",
            "A small number of regions makes fold results unstable; report each region, not only an average.",
            "This is not proof of transferability to unseen climates, sensors or forecast systems.",
            "Results are categorical verification, not probabilities, forecasts or warnings.",
        ],
    }
