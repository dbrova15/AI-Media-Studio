"""Монтаж готових відеосцен із переходами та аудіомайстром."""

from .runtime import run, tool


def transition_filter(style, count):
    progress = f"(N-1)/{max(1, count - 1)}"
    if style == "fade":
        return f"A*(1-({progress}))+B*({progress})"
    if style == "dissolve":
        threshold = "mod(floor(X/3)*37+floor(Y/3)*53,997)/997"
    elif style == "wipeleft":
        threshold = "1-X/W"
    else:
        threshold = "X/W"
    return f"if(lte({threshold},{progress}),B,A)"


def edit_filters(spans, fps):
    filters, pieces = [], []
    for index, span in enumerate(spans):
        length = span["end"] - span["start"]
        incoming = span["overlap"]
        outgoing = spans[index + 1]["overlap"] if index + 1 < len(spans) else 0
        parts = [(f"body{index}", incoming, length - outgoing)]
        if incoming:
            parts.append((f"head{index}", 0, incoming))
        if outgoing:
            parts.append((f"tail{index}", length - outgoing, length))
        source = f"[{index}:v]fps={fps},format=yuv420p"
        if len(parts) > 1:
            filters.append(f"{source},split={len(parts)}" + "".join(f"[{tag}_src]" for tag, *_ in parts))
        for tag, start, end in parts:
            branch = f"[{tag}_src]" if len(parts) > 1 else source + ","
            filters.append(f"{branch}trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[{tag}]")
        if incoming:
            effect = transition_filter(span["transition"], incoming)
            filters.append(f"[tail{index-1}][head{index}]blend=all_expr='{effect}':shortest=1[transition{index}]")
            pieces.append(f"[transition{index}]")
        pieces.append(f"[body{index}]")
    filters.append(f"{''.join(pieces)}concat=n={len(pieces)}:v=1:a=0,"
                   "scale=in_range=auto:out_range=tv,format=yuv420p[out]")
    return filters


def assemble(clips, spans, fps, mix, output):
    args = [tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-n"]
    for clip in clips:
        args.extend(["-i", clip])
    run([*args, "-i", mix, "-filter_complex_threads", "2", "-filter_complex", ";".join(edit_filters(spans, fps)),
         "-map", "[out]", "-map", f"{len(clips)}:a", "-r", fps,
         "-frames:v", spans[-1]["end"], "-c:v", "libopenh264", "-b:v", "12M", "-threads:v", "4",
         "-color_range", "tv",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", output])
