from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from app.models import User, Match, Prediction, Result, Team

def calculate_match_points(
    p_home: Optional[int], 
    p_away: Optional[int], 
    m_home: Optional[int], 
    m_away: Optional[int], 
    is_brazil: bool = False
) -> Dict[str, Any]:
    """
    Calculates points and stats for a single match prediction.
    Returns a dict with:
      - points (int)
      - exact (bool)
      - draw_correct (bool)
      - winner_goals_correct (bool)
      - loser_goals_correct (bool)
      - only_winner (bool)
    """
    points = 0
    exact = False
    draw_correct = False
    winner_goals_correct = False
    loser_goals_correct = False
    only_winner = False

    # Check for missing values (represented as null)
    if p_home is None or p_away is None or m_home is None or m_away is None:
        return {
            "points": 0,
            "exact": False,
            "draw_correct": False,
            "winner_goals_correct": False,
            "loser_goals_correct": False,
            "only_winner": False
        }

    # 1. Exact score
    if p_home == m_home and p_away == m_away:
        points = 5
        exact = True
    else:
        # Check outcomes: 1 = home win, -1 = away win, 0 = draw
        actual_outcome = 1 if m_home > m_away else (-1 if m_home < m_away else 0)
        predicted_outcome = 1 if p_home > p_away else (-1 if p_away > p_home else 0)

        if actual_outcome == predicted_outcome:
            # Correct winner/draw, but not exact score
            if actual_outcome == 0:
                # Correct draw, wrong score (e.g. predicted 1-1, final 2-2)
                points = 2
                draw_correct = True
            else:
                # Correct winner, wrong score
                # Determine actual winner/loser and predicted winner/loser
                if actual_outcome == 1:
                    act_w, act_l = m_home, m_away
                    pred_w, pred_l = p_home, p_away
                else:
                    act_w, act_l = m_away, m_home
                    pred_w, pred_l = p_away, p_home

                # Check correct goals
                w_correct = (pred_w == act_w)
                l_correct = (pred_l == act_l)

                if w_correct and not l_correct:
                    # Correct winner + winner's goals
                    points = 3
                    winner_goals_correct = True
                elif l_correct and not w_correct:
                    # Correct winner + loser's goals
                    points = 2
                    loser_goals_correct = True
                else:
                    # Correct winner, both goals wrong
                    points = 1
                    only_winner = True
        else:
            # Wrong winner / outcome
            points = 0

    if is_brazil:
        points *= 2

    return {
        "points": points,
        "exact": exact,
        "draw_correct": draw_correct,
        "winner_goals_correct": winner_goals_correct,
        "loser_goals_correct": loser_goals_correct,
        "only_winner": only_winner
    }

def get_standings(db: Session, date: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Computes standings dynamically based on predictions and results in the database.
    Admin users are excluded.
    Returns a sorted list of standings.
    Can be filtered by a specific date (YYYY-MM-DD).
    """
    # 1. Fetch users and filter matches by date if provided
    users = db.query(User).filter(User.is_admin == False).all()
    
    if date:
        matches = db.query(Match).filter(Match.datetime.like(f"{date}%")).all()
    else:
        matches = db.query(Match).all()
        
    matches_map = {m.id: m for m in matches}
    match_ids = list(matches_map.keys())

    if match_ids:
        results = db.query(Result).filter(Result.match_id.in_(match_ids)).all()
        predictions = db.query(Prediction).filter(Prediction.match_id.in_(match_ids)).all()
    else:
        results = []
        predictions = []
        
    # Store results in a dictionary for O(1) lookup
    results_map = {r.match_id: r for r in results}
    
    # Group predictions by user_id
    user_predictions = {}
    for p in predictions:
        if p.user_id not in user_predictions:
            user_predictions[p.user_id] = []
        user_predictions[p.user_id].append(p)

    standings_list = []

    # 2. Calculate stats for each user
    for user in users:
        user_preds = user_predictions.get(user.id, [])
        
        points = 0
        exact_scores = 0
        draws = 0
        winner_scores = 0
        loser_scores = 0
        only_winner = 0

        for pred in user_preds:
            res = results_map.get(pred.match_id)
            if not res or res.home_score is None or res.away_score is None:
                continue # Match has no result yet, no points
            
            match = matches_map.get(pred.match_id)
            is_brazil = match.is_brazil if match else False

            calc = calculate_match_points(
                p_home=pred.home_score,
                p_away=pred.away_score,
                m_home=res.home_score,
                m_away=res.away_score,
                is_brazil=is_brazil
            )

            points += calc["points"]
            if calc["exact"]:
                exact_scores += 1
            elif calc["draw_correct"]:
                draws += 1
            elif calc["winner_goals_correct"]:
                winner_scores += 1
            elif calc["loser_goals_correct"]:
                loser_scores += 1
            elif calc["only_winner"]:
                only_winner += 1

        standings_list.append({
            "name": user.name,
            "points": points,
            "exact_scores": exact_scores,
            "draws": draws,
            "winner_scores": winner_scores,
            "loser_scores": loser_scores,
            "only_winner": only_winner,
            "tie_key": (points, exact_scores, draws, winner_scores, loser_scores, only_winner)
        })

    # 3. Sort by criteria (points desc, exact desc, draws desc, winner_scores desc, loser_scores desc, only_winner desc)
    standings_list.sort(key=lambda x: x["tie_key"], reverse=True)

    # 4. Group by tie_key to identify ties where a raffle/sorteio is needed
    tie_groups = {}
    for item in standings_list:
        key = item["tie_key"]
        if key not in tie_groups:
            tie_groups[key] = []
        tie_groups[key].append(item)

    # 5. Build final output with ranks and "sorteio necessário" flag
    ranked_standings = []
    current_rank = 1
    
    for i, item in enumerate(standings_list):
        key = item["tie_key"]
        is_tied = len(tie_groups[key]) > 1
        
        # Calculate rank: standard dense/competition ranking (e.g. 1, 2, 2, 4)
        if i > 0 and standings_list[i-1]["tie_key"] != key:
            current_rank = i + 1

        ranked_standings.append({
            "position": current_rank,
            "name": item["name"],
            "points": item["points"],
            "exact_scores": item["exact_scores"],
            "draws": item["draws"],
            "winner_scores": item["winner_scores"],
            "loser_scores": item["loser_scores"],
            "only_winner": item["only_winner"],
            "tie_breaker_note": "empate — sorteio necessário" if is_tied else None
        })

    return ranked_standings
