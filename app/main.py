from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import csv
import io

from app.database import get_db
from app.models import User, Match, Team, Prediction, Result, Setting
from app.schemas import (
    UserCreate, UserLogin, UserOut, Token, 
    MatchOut, PredictionItem, PredictionSaveRequest, PredictionOut,
    SettingOut, SettingUpdate, StandingRow, AdminStats, ResultCreate, ResultOut
)
from app.auth import get_password_hash, verify_password, create_access_token, get_current_user, get_admin_user
from app.scoring import get_standings
from app.config import CORS_ORIGINS
from app.database import engine, Base
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables if they do not exist
    Base.metadata.create_all(bind=engine)
    # Seed database if there are no matches
    from app.database import SessionLocal
    from app.models import Match
    from app.seed import seed_db
    db = SessionLocal()
    try:
        if db.query(Match).count() == 0:
            print("No matches found in database. Seeding database...")
            seed_db()
    except Exception as e:
        print(f"Error seeding database on startup: {e}")
    finally:
        db.close()
    yield

app = FastAPI(
    title="Bolão do Macelo, Macelo! Copa do Mundo 2026",
    lifespan=lifespan
)

# Configure CORS
allow_all = len(CORS_ORIGINS) == 1 and CORS_ORIGINS[0] == "*"
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=not allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

BR_TZ = timezone(timedelta(hours=-3))

def is_predictions_locked_check(db: Session) -> bool:
    """
    Checks if predictions are locked based on db flag or deadline.
    """
    setting = db.query(Setting).first()
    if not setting:
        return False
    
    if setting.predictions_locked:
        return True
    
    try:
        deadline = datetime.fromisoformat(setting.prediction_deadline)
        if deadline.tzinfo is None:
            # Compare naive BR time
            now_br = datetime.now(timezone.utc).astimezone(BR_TZ).replace(tzinfo=None)
            if now_br > deadline:
                return True
        else:
            # Compare timezone-aware
            if datetime.now(timezone.utc) > deadline:
                return True
    except Exception as e:
        print(f"Error checking deadline: {e}")
        
    return False


# --- Auth Routes ---

@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    # Check if email already registered
    existing_user = db.query(User).filter(User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já está cadastrado."
        )
    
    hashed_pwd = get_password_hash(user_in.password)
    new_user = User(
        name=user_in.name,
        email=user_in.email,
        password_hash=hashed_pwd,
        is_admin=False
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/auth/login", response_model=Token)
def login(user_in: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == user_in.email).first()
    if not user or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="E-mail ou senha incorretos."
        )
    
    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


# --- User Routes ---

@app.get("/matches", response_model=List[MatchOut])
def get_matches(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Returns the list of all matches. Common users can fetch this.
    Matches include teams and actual results (if entered).
    """
    matches = db.query(Match).order_by(Match.id).all()
    return matches

@app.get("/predictions/me", response_model=List[PredictionOut])
def get_my_predictions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Returns predictions of the current logged-in user.
    """
    predictions = db.query(Prediction).filter(Prediction.user_id == current_user.id).all()
    return predictions

@app.post("/predictions/save-all")
def save_predictions(
    req: PredictionSaveRequest, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    """
    Saves or updates all user predictions.
    Validates that:
    - Predictions are not locked (either by deadline or by manual block)
    - Scores are non-negative
    - Users cannot save predictions if they are admins (admins don't participate)
    """
    if current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administradores não participam do bolão e não salvam palpites."
        )

    # 1. Check lock
    if is_predictions_locked_check(db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Os palpites estão bloqueados. A data limite expirou ou o administrador encerrou o período de palpites."
        )

    # 2. Save predictions
    for item in req.predictions:
        if (item.home_score is not None and item.home_score < 0) or (item.away_score is not None and item.away_score < 0):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Os placares não podem ser negativos."
            )
        
        # Check if prediction exists
        pred = db.query(Prediction).filter(
            Prediction.user_id == current_user.id,
            Prediction.match_id == item.match_id
        ).first()
        
        if pred:
            pred.home_score = item.home_score
            pred.away_score = item.away_score
        else:
            new_pred = Prediction(
                user_id=current_user.id,
                match_id=item.match_id,
                home_score=item.home_score,
                away_score=item.away_score
            )
            db.add(new_pred)
            
    db.commit()
    return {"message": "Palpites salvos com sucesso!"}

@app.get("/standings", response_model=List[StandingRow])
def get_standings_route(
    date: Optional[str] = None, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    """
    Returns the leaderboard of users sorted by points and tie-breakers.
    Can be filtered by date YYYY-MM-DD.
    """
    standings = get_standings(db, date=date)
    return standings

@app.get("/predictions/status")
def get_predictions_status(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Returns lock status and deadline so the frontend can determine if predictions are editable.
    Available to all authenticated users (not just admins).
    """
    setting = db.query(Setting).first()
    locked = is_predictions_locked_check(db)
    return {
        "predictions_locked": locked,
        "prediction_deadline": setting.prediction_deadline if setting else "2026-06-07T17:00:00"
    }


# --- Admin Routes ---

@app.get("/admin/users", response_model=List[UserOut])
def get_users_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    List all users.
    """
    users = db.query(User).all()
    return users

@app.delete("/admin/users/{user_id}")
def delete_user_admin(user_id: int, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Deletes a user. Admin cannot delete themselves.
    """
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode excluir o seu próprio usuário de administrador."
        )
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado."
        )
        
    db.delete(user)
    db.commit()
    return {"message": "Usuário excluído com sucesso."}

@app.get("/admin/users/{user_id}/predictions", response_model=List[PredictionOut])
def get_user_predictions_admin(
    user_id: int, 
    db: Session = Depends(get_db), 
    admin: User = Depends(get_admin_user)
):
    """
    Returns predictions of a specific user for admin review.
    """
    predictions = db.query(Prediction).filter(Prediction.user_id == user_id).all()
    return predictions

@app.get("/admin/settings", response_model=SettingOut)
def get_settings_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Get current settings.
    """
    setting = db.query(Setting).first()
    if not setting:
        # Create default settings if they don't exist
        setting = Setting(predictions_locked=False, prediction_deadline="2026-06-07T17:00:00")
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting

@app.put("/admin/settings/lock", response_model=SettingOut)
def lock_predictions_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Manually locks predictions.
    """
    setting = db.query(Setting).first()
    if setting:
        setting.predictions_locked = True
        db.commit()
        db.refresh(setting)
    return setting

@app.put("/admin/settings/unlock", response_model=SettingOut)
def unlock_predictions_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Manually unlocks predictions.
    """
    setting = db.query(Setting).first()
    if setting:
        setting.predictions_locked = False
        db.commit()
        db.refresh(setting)
    return setting

@app.get("/admin/matches", response_model=List[MatchOut])
def get_matches_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    List matches for admin result input.
    """
    return db.query(Match).order_by(Match.id).all()

@app.put("/admin/matches/{match_id}/result", response_model=ResultOut)
def enter_match_result(
    match_id: int, 
    res_in: ResultCreate, 
    db: Session = Depends(get_db), 
    admin: User = Depends(get_admin_user)
):
    """
    Enters or edits a match official result.
    Recalculates points automatically since scores are calculated dynamically.
    """
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Jogo não encontrado."
        )

    # Check if result already exists
    res = db.query(Result).filter(Result.match_id == match_id).first()
    if res:
        res.home_score = res_in.home_score
        res.away_score = res_in.away_score
    else:
        res = Result(
            match_id=match_id,
            home_score=res_in.home_score,
            away_score=res_in.away_score
        )
        db.add(res)

    db.commit()
    db.refresh(res)
    return res

@app.delete("/admin/matches/{match_id}/result")
def delete_match_result(
    match_id: int, 
    db: Session = Depends(get_db), 
    admin: User = Depends(get_admin_user)
):
    """
    Deletes a match official result.
    Recalculates points automatically since scores are calculated dynamically.
    """
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Jogo não encontrado."
        )

    res = db.query(Result).filter(Result.match_id == match_id).first()
    if res:
        db.delete(res)
        db.commit()
    return {"message": "Resultado oficial removido com sucesso!"}

@app.post("/admin/recalculate-scores")
def recalculate_scores_admin(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Forces recalculation (dynamic standings ensure this, but we offer a route to confirm).
    """
    # Standings are calculated dynamically, so this just confirms and returns success
    return {"message": "Pontuações recalculadas com sucesso!"}

@app.get("/admin/stats", response_model=AdminStats)
def get_admin_stats(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """
    Returns general system stats for admin dashboard:
    - total registered users (excluding admin)
    - total predictions sent (distinct users with at least one filled prediction)
    - lock status
    - deadline
    """
    total_users = db.query(User).filter(User.is_admin == False).count()
    
    # Count distinct users who have at least one completed prediction (home_score and away_score are not null)
    total_predictions = db.query(Prediction.user_id)\
        .join(User, User.id == Prediction.user_id)\
        .filter(User.is_admin == False)\
        .filter(Prediction.home_score.isnot(None), Prediction.away_score.isnot(None))\
        .distinct()\
        .count()
        
    setting = db.query(Setting).first()
    locked_state = is_predictions_locked_check(db)
    
    return {
        "total_users": total_users,
        "total_predictions": total_predictions,
        "predictions_locked": locked_state,
        "prediction_deadline": setting.prediction_deadline if setting else "2026-06-07T17:00:00"
    }

@app.get("/admin/standings/export")
def export_standings_admin(
    date: Optional[str] = None, 
    db: Session = Depends(get_db), 
    admin: User = Depends(get_admin_user)
):
    """
    Exports standings as a CSV file.
    Can be filtered by date.
    """
    standings = get_standings(db, date=date)
    
    output = io.StringIO()
    output.write('\ufeff')  # UTF-8 BOM
    writer = csv.writer(output, delimiter=';')
    
    # Headers
    writer.writerow([
        "Posição", 
        "Nome", 
        "Pontos", 
        "Acertos Placar Exato", 
        "Acertos de Empate", 
        "Acertos Placar do Vencedor", 
        "Acertos Placar do Perdedor", 
        "Acertos Apenas de Vencedor",
        "Data do Filtro"
    ])
    
    # Rows
    for row in standings:
        writer.writerow([
            row["position"],
            row["name"],
            row["points"],
            row["exact_scores"],
            row["draws"],
            row["winner_scores"],
            row["loser_scores"],
            row["only_winner"],
            date if date else "Geral"
        ])
    
    csv_content = output.getvalue()
    filename = f"classificacao_{date}.csv" if date else "classificacao_geral.csv"
    
    return StreamingResponse(
        io.BytesIO(csv_content.encode('utf-8-sig')),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
