import os
import sys
import time

LOGO_LINES = [
    "           ▄          ",
    "          ▄█          ",
    "        ▀▄▄█▄▀        ",
    "       ▀▄▄▄█▄▄▀       ",
    "      █▄  ██  ▄█      ",
    "     ▄ ▀▀▀██▀▀▀ ▄     ",
    "   ▄  ▀█▄▄██▄▄█▀  ▄   ",
    "    █▄   ▀██▀   ▄█    ",
    "  █  ▀▀████████▀▀  █  ",
    "█ ▀█▄▄   ████   ▄▄█▀ ▄",
    "▀█▄ ▀▀██████████▀▀  █▀",
    " ▀██▄▄   ████    ▄██▀ ",
    "   ▀▀████████████▀▀   ",
    "       ▀▀████▀▀       ",
    "         █████        ",
    "         █████        ",
    "        ██████        ",
    "        ██████        ",
]

# Slices: (start_line, end_line)
PIECES = [
    (0, 2),    # Spire tip
    (2, 4),    # Tier 1
    (4, 6),    # Tier 2
    (6, 8),    # Tier 3
    (8, 10),   # Tier 4
    (10, 12),  # Tier 5
    (12, 14),  # Tier 6
    (14, 18),  # Trunk
]

TOTAL_LINES = len(LOGO_LINES)
LOGO_WIDTH = max(len(line) for line in LOGO_LINES)


def play_banner_animation(speed: float = 0.018):
    """Animate the logo dividing into horizontal pieces falling and stacking from bottom to top."""
    if not sys.stdout.isatty():
        # Fallback for non-interactive output
        for line in LOGO_LINES:
            print(line)
        return

    try:
        # Hide cursor
        sys.stdout.write("\033[?25l")
        sys.stdout.flush()

        try:
            term_cols = os.get_terminal_size().columns
        except Exception:
            term_cols = 80
        pad_x = max(0, (term_cols - LOGO_WIDTH) // 2)
        indent = " " * pad_x

        # Pre-allocate terminal space
        sys.stdout.write("\n" * TOTAL_LINES)
        sys.stdout.flush()

        # Canvas initialized to empty lines
        stacked_canvas = [None] * TOTAL_LINES

        # Stack pieces from bottom to top
        for piece_idx in reversed(range(len(PIECES))):
            start_l, end_l = PIECES[piece_idx]
            piece_height = end_l - start_l
            piece_slice = LOGO_LINES[start_l:end_l]
            target_pos = start_l

            # Piece drops from top (y=0) to its target_pos
            step = 1 if target_pos < 6 else 2
            curr_y = 0

            while curr_y <= target_pos:
                # Build frame
                frame_lines = []
                for row in range(TOTAL_LINES):
                    # Check if currently falling piece covers this row
                    if curr_y <= row < curr_y + piece_height:
                        slice_offset = row - curr_y
                        content = piece_slice[slice_offset]
                        # Falling piece in bright cyan/electric blue
                        frame_lines.append(f"{indent}\033[96;1m{content}\033[0m")
                    elif stacked_canvas[row] is not None:
                        # Already stacked piece in crisp white
                        frame_lines.append(f"{indent}\033[97m{stacked_canvas[row]}\033[0m")
                    else:
                        frame_lines.append(f"{indent}{' ' * LOGO_WIDTH}")

                # Draw frame in-place: move up TOTAL_LINES and render
                sys.stdout.write(f"\033[{TOTAL_LINES}A\r" + "\n".join(frame_lines) + "\n")
                sys.stdout.flush()
                time.sleep(speed)

                if curr_y == target_pos:
                    break
                curr_y = min(target_pos, curr_y + step)

            # Lock piece into stacked canvas
            for i, row in enumerate(range(start_l, end_l)):
                stacked_canvas[row] = piece_slice[i]

            # Brief landing flash
            landing_frame = []
            for row in range(TOTAL_LINES):
                if start_l <= row < end_l:
                    landing_frame.append(f"{indent}\033[97;1m{stacked_canvas[row]}\033[0m")
                elif stacked_canvas[row] is not None:
                    landing_frame.append(f"{indent}\033[97m{stacked_canvas[row]}\033[0m")
                else:
                    landing_frame.append(f"{indent}{' ' * LOGO_WIDTH}")

            sys.stdout.write(f"\033[{TOTAL_LINES}A\r" + "\n".join(landing_frame) + "\n")
            sys.stdout.flush()
            time.sleep(speed * 0.8)

        # Final assemble shimmer / settle
        time.sleep(0.06)
        final_frame = [f"{indent}\033[97;1m{line}\033[0m" for line in LOGO_LINES]
        sys.stdout.write(f"\033[{TOTAL_LINES}A\r" + "\n".join(final_frame) + "\n")
        sys.stdout.flush()
        time.sleep(0.08)

        # Settle to clean bright white
        final_frame = [f"{indent}\033[97m{line}\033[0m" for line in LOGO_LINES]
        sys.stdout.write(f"\033[{TOTAL_LINES}A\r" + "\n".join(final_frame) + "\n\n")
        sys.stdout.flush()

    except KeyboardInterrupt:
        # If user hits Ctrl+C to skip, display full logo immediately
        sys.stdout.write(f"\033[{TOTAL_LINES}A\r")
        for line in LOGO_LINES:
            sys.stdout.write(f"{indent}{line}\n")
        sys.stdout.write("\n")
        sys.stdout.flush()
    finally:
        # Always restore cursor and color
        sys.stdout.write("\033[?25h\033[0m")
        sys.stdout.flush()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        os.system("")
    play_banner_animation()
