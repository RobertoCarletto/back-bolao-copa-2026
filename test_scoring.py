from app.scoring import calculate_match_points

def test_scoring_cases():
    print("Running scoring logic tests (exclusive categories)...")
    
    # Format of cases: 
    # (pred_home, pred_away, match_home, match_away, is_brazil, expected_points, expected_exact, expected_draw, expected_winner_goals, expected_loser_goals, expected_only_winner)
    cases = [
        # Normal Matches
        (2, 1, 2, 1, False, 5, True, False, False, False, False),     # Exact score (win)
        (1, 1, 1, 1, False, 5, True, False, False, False, False),     # Exact score (draw)
        (3, 1, 3, 2, False, 3, False, False, True, False, False),     # Correct winner, correct winner goals, incorrect loser goals
        (2, 0, 3, 0, False, 2, False, False, False, True, False),     # Correct winner, incorrect winner goals, correct loser goals
        (2, 2, 1, 1, False, 2, False, True, False, False, False),      # Correct draw, wrong score
        (2, 1, 3, 0, False, 1, False, False, False, False, True),      # Correct winner, both goals wrong
        (1, 2, 2, 1, False, 0, False, False, False, False, False),     # Wrong winner (opposite winner)
        (1, 1, 2, 1, False, 0, False, False, False, False, False),     # Wrong outcome (draw predicted, win occurred)
        (2, 1, 1, 1, False, 0, False, False, False, False, False),     # Wrong outcome (win predicted, draw occurred)
        
        # Brazil Matches (Double Points)
        (2, 1, 2, 1, True, 10, True, False, False, False, False),     # Exact score (win) - doubled
        (1, 1, 1, 1, True, 10, True, False, False, False, False),     # Exact score (draw) - doubled
        (3, 1, 3, 2, True, 6, False, False, True, False, False),      # Correct winner, correct winner goals - doubled
        (2, 0, 3, 0, True, 4, False, False, False, True, False),      # Correct winner, correct loser goals - doubled
        (2, 2, 1, 1, True, 4, False, True, False, False, False),       # Correct draw, wrong score - doubled
        (2, 1, 3, 0, True, 2, False, False, False, False, True),       # Correct winner, both goals wrong - doubled
        (1, 2, 2, 1, True, 0, False, False, False, False, False),      # Wrong outcome - doubled (0 * 2 = 0)
        
        # Null Cases (no results or missing prediction placar)
        (None, 1, 2, 1, False, 0, False, False, False, False, False),
        (2, None, 2, 1, False, 0, False, False, False, False, False),
        (2, 1, None, 1, False, 0, False, False, False, False, False),
        (2, 1, 2, None, False, 0, False, False, False, False, False),
    ]
    
    passed_all = True
    for idx, (ph, pa, mh, ma, is_br, exp_pts, exp_ex, exp_dr, exp_wg, exp_lg, exp_ow) in enumerate(cases):
        res = calculate_match_points(ph, pa, mh, ma, is_br)
        assert res["points"] == exp_pts, f"Case {idx} failed points: expected {exp_pts}, got {res['points']}"
        assert res["exact"] == exp_ex, f"Case {idx} failed exact: expected {exp_ex}, got {res['exact']}"
        assert res["draw_correct"] == exp_dr, f"Case {idx} failed draw_correct: expected {exp_dr}, got {res['draw_correct']}"
        assert res["winner_goals_correct"] == exp_wg, f"Case {idx} failed winner_goals_correct: expected {exp_wg}, got {res['winner_goals_correct']}"
        assert res["loser_goals_correct"] == exp_lg, f"Case {idx} failed loser_goals_correct: expected {exp_lg}, got {res['loser_goals_correct']}"
        assert res["only_winner"] == exp_ow, f"Case {idx} failed only_winner: expected {exp_ow}, got {res['only_winner']}"
        print(f"Case {idx} passed: pred={ph}-{pa}, match={mh}-{ma}, is_br={is_br} -> pts={res['points']}")
        
    print("All scoring logic tests PASSED successfully!")

if __name__ == "__main__":
    test_scoring_cases()
