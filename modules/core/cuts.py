class Cuts:
    """The clip as consecutive [start, end, keep] pieces, in milliseconds."""

    def __init__(self, duration):
        self.pieces = [[0, duration, True]]
        self.undos = []
        self.redos = []

    def apply(self, change, *args):
        """Run split, toggle or trim so that it can be undone."""
        before = [piece[:] for piece in self.pieces]
        change(*args)
        if self.pieces != before:
            self.undos.append(before)
            self.redos.clear()

    def undo(self):
        if self.undos:
            self.redos.append(self.pieces)
            self.pieces = self.undos.pop()

    def redo(self):
        if self.redos:
            self.undos.append(self.pieces)
            self.pieces = self.redos.pop()

    def at(self, pos):
        return next((p for p in self.pieces if pos < p[1]), self.pieces[-1])

    def split(self, pos):
        piece = self.at(pos)
        start, end, keep = piece
        if start < pos < end:
            piece[1] = pos
            self.pieces.insert(self.pieces.index(piece) + 1, [pos, end, keep])

    def any_kept(self, positions):
        return any(self.at(pos)[2] for pos in positions)

    def toggle(self, *positions):
        """Remove the pieces at these positions, or restore them if all are already removed."""
        keep = not self.any_kept(positions)
        for pos in positions:
            self.at(pos)[2] = keep

    def trim(self, pos, before):
        """Remove everything before (or after) pos."""
        self.split(pos)
        for piece in self.pieces:
            if (piece[1] <= pos) if before else (piece[0] >= pos):
                piece[2] = False

    def previous_clip(self, pos):
        """The closest start of a kept piece before pos, or the very first one."""
        starts = [start for start, _, keep in self.pieces if keep]
        return max((start for start in starts if start < pos), default=starts[0] if starts else pos)

    def next_clip(self, pos):
        """The next start of a kept piece, or the end of the last one."""
        starts = [start for start, _, keep in self.pieces if keep and start > pos]
        ranges = self.kept()
        return starts[0] if starts else ranges[-1][1] - 1 if ranges else pos

    def kept(self):
        """Ranges to export, with untouched splits joined back together."""
        ranges = []
        for start, end, keep in self.pieces:
            if keep and ranges and ranges[-1][1] == start:
                ranges[-1][1] = end
            elif keep:
                ranges.append([start, end])
        return ranges
