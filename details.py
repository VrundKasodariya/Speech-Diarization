"""
details.py

Offline analytics script that reads diarized transcript segments from JSON and writes
CSV summaries plus a small HTML report. Uses matplotlib for chart rendering.

Default input:
 - segments_with_text.json
Fallback input typo supported:
 - segments_with_text.jsom
"""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def ensure_dir(path: Path):
    path.mkdir(parents=True, exist_ok=True)


def resolve_input(path_str: str) -> Path:
    path = Path(path_str)
    if path.exists():
        return path
    if path.suffix.lower() == ".jsom":
        alt = path.with_suffix(".json")
        if alt.exists():
            return alt
    return path


def safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def word_count(text: str) -> int:
    return len((text or "").strip().split())


def count_questions(text: str) -> int:
    return (text or "").count("?")


def count_keyword_hits(text: str, keywords) -> int:
    lowered = (text or "").lower()
    return sum(1 for kw in keywords if kw in lowered)


def gini(values) -> float:
    if not values:
        return 0.0
    vals = [v for v in values if v >= 0]
    if not vals:
        return 0.0
    total = sum(vals)
    if total == 0:
        return 0.0
    vals.sort()
    n = len(vals)
    cum = 0.0
    for i, v in enumerate(vals, 1):
        cum += i * v
    return (2 * cum) / (n * total) - (n + 1) / n


ACTION_KEYWORDS = [
    "action item",
    "action",
    "todo",
    "to-do",
    "follow up",
    "follow-up",
    "next step",
    "owner",
    "assign",
    "assignment",
    "deliver",
]

DECISION_KEYWORDS = [
    "decide",
    "decision",
    "decided",
    "agree",
    "agreed",
    "approved",
    "approve",
    "we will",
    "we'll",
    "let's",
]


def build_augmented_rows(segments):
    rows = []
    cumulative_words = 0
    prev_end = None
    for seg in segments:
        start_s = safe_float(seg.get("start"), 0.0)
        end_s = safe_float(seg.get("end"), start_s)
        duration_s = max(0.0, end_s - start_s)
        text = (seg.get("text") or "").strip()
        words = word_count(text)
        question_count = count_questions(text)
        action_item_count = count_keyword_hits(text, ACTION_KEYWORDS)
        decision_count = count_keyword_hits(text, DECISION_KEYWORDS)
        response_gap_s = max(0.0, start_s - prev_end) if prev_end is not None else 0.0
        cumulative_words += words
        avg_wps = (words / duration_s) if duration_s > 0 else 0.0
        wpm = avg_wps * 60.0
        rows.append(
            {
                "speaker": seg.get("speaker", "UNKNOWN"),
                "start_s": round(start_s, 3),
                "end_s": round(end_s, 3),
                "duration_s": round(duration_s, 3),
                "word_count": words,
                "question_count": question_count,
                "action_item_count": action_item_count,
                "decision_count": decision_count,
                "response_gap_s": round(response_gap_s, 3),
                "avg_wps": round(avg_wps, 3),
                "wpm": round(wpm, 2),
                "wpm_check": round(wpm, 2),
                "cumulative_words": cumulative_words,
                "text": text,
            }
        )
        prev_end = end_s
    return rows


def compute_overall(rows):
    if not rows:
        return {
            "num_segments": 0,
            "total_time_s": 0.0,
            "speech_time_s": 0.0,
            "speech_percent": 0.0,
            "total_words": 0,
            "overall_wpm": 0.0,
            "mean_wpm": 0.0,
            "median_wpm": 0.0,
            "mean_duration_s": 0.0,
            "median_duration_s": 0.0,
            "longest_segment_s": 0.0,
            "shortest_segment_s": 0.0,
            "avg_turn_length_s": 0.0,
            "longest_monologue_s": 0.0,
            "silence_time_s": 0.0,
            "silence_percent": 0.0,
            "question_count": 0,
            "questions_per_min": 0.0,
            "action_item_count": 0,
            "action_items_per_min": 0.0,
            "decision_count": 0,
            "decisions_per_min": 0.0,
            "avg_response_gap_s": 0.0,
            "talk_time_gini": 0.0,
        }

    durations = [r["duration_s"] for r in rows]
    wpms = [r["wpm"] for r in rows]
    total_words = sum(r["word_count"] for r in rows)
    speech_time = sum(durations)
    total_time = max(r["end_s"] for r in rows) - min(r["start_s"] for r in rows)
    if total_time < 0:
        total_time = speech_time
    overall_wpm = (total_words / speech_time * 60.0) if speech_time > 0 else 0.0

    avg_turn_length = mean(durations) if durations else 0.0
    longest_monologue = max(durations) if durations else 0.0
    silence_time = max(0.0, total_time - speech_time)
    silence_percent = (silence_time / total_time * 100.0) if total_time > 0 else 0.0

    question_count = sum(r.get("question_count", 0) for r in rows)
    action_item_count = sum(r.get("action_item_count", 0) for r in rows)
    decision_count = sum(r.get("decision_count", 0) for r in rows)
    minutes = total_time / 60.0 if total_time > 0 else 0.0
    questions_per_min = question_count / minutes if minutes > 0 else 0.0
    action_items_per_min = action_item_count / minutes if minutes > 0 else 0.0
    decisions_per_min = decision_count / minutes if minutes > 0 else 0.0

    gaps = []
    for i in range(1, len(rows)):
        gap = rows[i]["start_s"] - rows[i - 1]["end_s"]
        if gap >= 0:
            gaps.append(gap)
    avg_response_gap = mean(gaps) if gaps else 0.0

    speaker_time = {}
    for r in rows:
        spk = r.get("speaker", "UNKNOWN")
        speaker_time[spk] = speaker_time.get(spk, 0.0) + r.get("duration_s", 0.0)
    talk_time_gini = gini(list(speaker_time.values()))

    return {
        "num_segments": len(rows),
        "total_time_s": round(total_time, 3),
        "speech_time_s": round(speech_time, 3),
        "speech_percent": round((speech_time / total_time * 100.0), 2) if total_time > 0 else 0.0,
        "total_words": total_words,
        "overall_wpm": round(overall_wpm, 2),
        "mean_wpm": round(mean(wpms), 2),
        "median_wpm": round(median(wpms), 2),
        "mean_duration_s": round(mean(durations), 3),
        "median_duration_s": round(median(durations), 3),
        "longest_segment_s": round(max(durations), 3),
        "shortest_segment_s": round(min(durations), 3),
        "avg_turn_length_s": round(avg_turn_length, 3),
        "longest_monologue_s": round(longest_monologue, 3),
        "silence_time_s": round(silence_time, 3),
        "silence_percent": round(silence_percent, 2),
        "question_count": question_count,
        "questions_per_min": round(questions_per_min, 3),
        "action_item_count": action_item_count,
        "action_items_per_min": round(action_items_per_min, 3),
        "decision_count": decision_count,
        "decisions_per_min": round(decisions_per_min, 3),
        "avg_response_gap_s": round(avg_response_gap, 3),
        "talk_time_gini": round(talk_time_gini, 3),
    }


def write_csv(path: Path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def save_fig(fig, out_path: Path):
    fig.tight_layout()
    fig.savefig(out_path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def plot_line(x_values, y_values, title: str, x_label: str, y_label: str, out_path: Path, color="#2563eb"):
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    ax.plot(x_values, y_values, marker="o", linewidth=2, color=color)
    ax.set_title(title)
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.grid(True, alpha=0.35)
    save_fig(fig, out_path)


def plot_bar(x_values, y_values, title: str, x_label: str, y_label: str, out_path: Path, color="#0ea5e9"):
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    ax.bar(x_values, y_values, color=color)
    ax.set_title(title)
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.grid(True, axis="y", alpha=0.35)
    save_fig(fig, out_path)


def plot_timeline(rows, out_path: Path):
    fig, ax = plt.subplots(figsize=(9.6, 3.0))
    if not rows:
        ax.set_title("Segment Timeline")
        ax.set_xlabel("Time (s)")
        save_fig(fig, out_path)
        return

    palette = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#334155"]
    spk_order = {}
    next_i = 0
    for r in rows:
        spk = r.get("speaker", "UNKNOWN")
        if spk not in spk_order:
            spk_order[spk] = next_i
            next_i += 1

    for spk, idx in spk_order.items():
        segments = []
        for r in rows:
            if r.get("speaker", "UNKNOWN") == spk:
                start = r["start_s"]
                duration = max(0.0, r["end_s"] - r["start_s"])
                segments.append((start, duration))
        ax.broken_barh(segments, (idx - 0.35, 0.7), facecolors=palette[idx % len(palette)])

    ax.set_title("Segment Timeline")
    ax.set_xlabel("Time (s)")
    ax.set_yticks(list(spk_order.values()))
    ax.set_yticklabels(list(spk_order.keys()))
    ax.grid(True, axis="x", alpha=0.35)
    save_fig(fig, out_path)


def plot_words_by_speaker(rows, out_path: Path):
    totals = {}
    for r in rows:
        spk = r.get("speaker", "UNKNOWN")
        totals[spk] = totals.get(spk, 0) + r.get("word_count", 0)

    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    if not totals:
        ax.set_title("Words by Speaker")
        save_fig(fig, out_path)
        return

    items = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    labels = [k for k, _ in items]
    values = [v for _, v in items]
    ax.barh(labels, values, color="#22c55e")
    ax.set_title("Words by Speaker")
    ax.set_xlabel("Words")
    ax.invert_yaxis()
    ax.grid(True, axis="x", alpha=0.35)
    save_fig(fig, out_path)


def plot_kpi_metrics(summary: dict, out_path: Path):
    fig, axes = plt.subplots(2, 1, figsize=(9.6, 6.5))

    timing_labels = ["Avg Turn (s)", "Longest Mono (s)", "Avg Resp Gap (s)", "Silence (s)"]
    timing_values = [
        summary.get("avg_turn_length_s", 0.0),
        summary.get("longest_monologue_s", 0.0),
        summary.get("avg_response_gap_s", 0.0),
        summary.get("silence_time_s", 0.0),
    ]
    axes[0].bar(timing_labels, timing_values, color="#0ea5e9")
    axes[0].set_title("Timing Metrics")
    axes[0].set_ylabel("Seconds")
    axes[0].grid(True, axis="y", alpha=0.35)

    balance_labels = ["Silence %", "Questions/min", "Actions/min", "Decisions/min", "Talk Gini"]
    balance_values = [
        summary.get("silence_percent", 0.0),
        summary.get("questions_per_min", 0.0),
        summary.get("action_items_per_min", 0.0),
        summary.get("decisions_per_min", 0.0),
        summary.get("talk_time_gini", 0.0),
    ]
    axes[1].bar(balance_labels, balance_values, color="#2563eb")
    axes[1].set_title("Engagement & Balance")
    axes[1].grid(True, axis="y", alpha=0.35)

    save_fig(fig, out_path)


def generate_charts(rows, summary: dict, output_dir: Path):
    charts_dir = output_dir / "charts"
    ensure_dir(charts_dir)
    if rows:
        mid_times = [((r["start_s"] + r["end_s"]) / 2.0) for r in rows]
        indices = list(range(1, len(rows) + 1))
        plot_line(mid_times, [r["wpm"] for r in rows], "WPM Over Time", "Time (s)", "WPM", charts_dir / "wpm_over_time.png")
        plot_bar(indices, [r["duration_s"] for r in rows], "Segment Duration", "Segment index", "Seconds", charts_dir / "segment_duration.png")
        plot_line(
            indices,
            [r["word_count"] for r in rows],
            "Word Count per Segment",
            "Segment index",
            "Word Count",
            charts_dir / "word_count_per_segment.png",
            color="#0ea5e9",
        )
        plot_line(
            indices,
            [r["question_count"] for r in rows],
            "Questions per Segment",
            "Segment index",
            "Questions",
            charts_dir / "questions_per_segment.png",
            color="#16a34a",
        )
        plot_line(
            indices,
            [r["action_item_count"] for r in rows],
            "Action Items per Segment",
            "Segment index",
            "Action Items",
            charts_dir / "action_items_per_segment.png",
            color="#d97706",
        )
        plot_line(
            indices,
            [r["decision_count"] for r in rows],
            "Decisions per Segment",
            "Segment index",
            "Decisions",
            charts_dir / "decisions_per_segment.png",
            color="#dc2626",
        )
        plot_line(
            indices,
            [r["response_gap_s"] for r in rows],
            "Response Gap per Segment",
            "Segment index",
            "Seconds",
            charts_dir / "response_gap_per_segment.png",
            color="#7c3aed",
        )
    else:
        plot_line([], [], "WPM Over Time", "Time (s)", "WPM", charts_dir / "wpm_over_time.png")
        plot_bar([], [], "Segment Duration", "Segment index", "Seconds", charts_dir / "segment_duration.png")
        plot_line([], [], "Word Count per Segment", "Segment index", "Word Count", charts_dir / "word_count_per_segment.png")
        plot_line([], [], "Questions per Segment", "Segment index", "Questions", charts_dir / "questions_per_segment.png")
        plot_line([], [], "Action Items per Segment", "Segment index", "Action Items", charts_dir / "action_items_per_segment.png")
        plot_line([], [], "Decisions per Segment", "Segment index", "Decisions", charts_dir / "decisions_per_segment.png")
        plot_line([], [], "Response Gap per Segment", "Segment index", "Seconds", charts_dir / "response_gap_per_segment.png")

    plot_timeline(rows, charts_dir / "segment_timeline.png")
    plot_words_by_speaker(rows, charts_dir / "words_by_speaker.png")
    plot_kpi_metrics(summary, charts_dir / "meeting_kpis.png")
    return [
        (
            "WPM Over Time",
            "charts/wpm_over_time.png",
            "Line chart of words per minute across the timeline. Each point is a segment, positioned at its midpoint time.",
        ),
        (
            "Segment Duration",
            "charts/segment_duration.png",
            "Bar chart of segment durations in seconds. Each bar represents one segment in chronological order.",
        ),
        (
            "Word Count per Segment",
            "charts/word_count_per_segment.png",
            "Line chart of word counts per segment. Higher points indicate denser or longer utterances.",
        ),
        (
            "Segment Timeline",
            "charts/segment_timeline.png",
            "Timeline showing when each speaker is active. Colored spans represent segments for each speaker.",
        ),
        (
            "Words by Speaker",
            "charts/words_by_speaker.png",
            "Horizontal bar chart of total words per speaker, sorted from most to least.",
        ),
        (
            "Questions per Segment",
            "charts/questions_per_segment.png",
            "Line chart of how many questions appear in each segment.",
        ),
        (
            "Action Items per Segment",
            "charts/action_items_per_segment.png",
            "Line chart of action-item keyword hits per segment.",
        ),
        (
            "Decisions per Segment",
            "charts/decisions_per_segment.png",
            "Line chart of decision keyword hits per segment.",
        ),
        (
            "Response Gap per Segment",
            "charts/response_gap_per_segment.png",
            "Line chart of the pause before each segment (seconds).",
        ),
        (
            "Meeting KPIs",
            "charts/meeting_kpis.png",
            "Summary bar charts of timing, engagement, and balance metrics for the meeting.",
        ),
    ]


def write_html_report(out_dir: Path, summary: dict, charts):
    html = [
        "<html><head><meta charset='utf-8'><title>Audio Analytics Report</title>",
        "<style>body{font-family:Segoe UI,Arial,sans-serif;margin:20px;color:#111827}table{border-collapse:collapse}th,td{border:1px solid #d1d5db;padding:6px 10px;vertical-align:top}img{max-width:100%;border:1px solid #d1d5db;margin:10px 0}</style>",
        "</head><body>",
    ]
    html.append("<h1>Audio Analytics Report</h1>")
    html.append("<p>Generated from segments_with_text JSON.</p>")
    html.append("<h2>Summary</h2>")
    html.append("<table border='1' cellpadding='6'>")
    for k, v in summary.items():
        html.append(f"<tr><th>{k}</th><td>{v}</td></tr>")
    html.append("</table>")
    html.append("<h2>Charts</h2>")
    for title, path, desc in charts:
        html.append(f"<h3>{title}</h3>")
        html.append(f"<p>{desc}</p>")
        html.append(f"<img src='{path}' alt='{title}'/>")
    html.append("</body></html>")
    (out_dir / "report.html").write_text("\n".join(html), encoding="utf-8")


def run(segments_path: Path, output_dir: Path):
    if not segments_path.exists():
        raise FileNotFoundError(f"Input file not found: {segments_path}")

    with segments_path.open("r", encoding="utf-8") as f:
        segments = json.load(f)
    if not isinstance(segments, list):
        raise ValueError("Expected input JSON to be a list of segment objects.")

    output_dir = output_dir.resolve()
    ensure_dir(output_dir)

    rows = build_augmented_rows(segments)
    summary = compute_overall(rows)
    charts = generate_charts(rows, summary, output_dir)

    if rows:
        write_csv(output_dir / "segments_augmented.csv", rows, list(rows[0].keys()))
        per_segment_fields = [
            "start_s",
            "end_s",
            "duration_s",
            "word_count",
            "question_count",
            "action_item_count",
            "decision_count",
            "response_gap_s",
            "wpm",
            "wpm_check",
            "avg_wps",
            "cumulative_words",
            "text",
        ]
        write_csv(
            output_dir / "summary_per_segment.csv",
            [{k: r.get(k) for k in per_segment_fields} for r in rows],
            per_segment_fields,
        )
    else:
        write_csv(output_dir / "segments_augmented.csv", [], ["speaker", "start_s", "end_s", "duration_s"])
        write_csv(
            output_dir / "summary_per_segment.csv",
            [],
            ["start_s", "end_s", "duration_s", "word_count", "response_gap_s", "text"],
        )

    write_csv(output_dir / "summary_overall.csv", [summary], list(summary.keys()))
    write_html_report(output_dir, summary, charts)

    print(f"Input used: {segments_path}")
    print(f"All outputs written to: {output_dir}")


def parse_args():
    p = argparse.ArgumentParser(description="Generate transcript analytics from segments_with_text JSON")
    p.add_argument("--segments", "-s", default="segments_with_text.json", help="Input JSON file with text segments")
    p.add_argument("--output", "-o", default="outputs/details_results", help="Output directory")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    segments_file = resolve_input(args.segments)
    run(segments_file, Path(args.output))
