import pitch


def test_a_player_without_a_match_has_no_difficulty():
    assert pitch.strip([]) is None


def test_the_hardest_match_sets_the_difficulty():
    assert pitch.strip([(1, True, 2), (2, False, 5)]) == pitch.FDR[5]


def test_leaves_out_what_the_font_cannot_draw():
    assert pitch.drawable("⚽ Los Pibes 🔥 · Ødegård") == "Los Pibes · Ødegård"
