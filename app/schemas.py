from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import List, Optional

# --- User & Auth Schemas ---
class UserCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=100)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    name: str
    email: str
    is_admin: bool

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None


# --- Team Schemas ---
class TeamOut(BaseModel):
    id: int
    name: str
    code: str
    flag_path: str

    class Config:
        from_attributes = True


# --- Result Schemas ---
class ResultCreate(BaseModel):
    home_score: Optional[int] = None
    away_score: Optional[int] = None

    @field_validator("home_score", "away_score")
    @classmethod
    def check_score(cls, v):
        if v is not None and v < 0:
            raise ValueError("O placar não pode ser negativo.")
        return v

class ResultOut(BaseModel):
    match_id: int
    home_score: Optional[int] = None
    away_score: Optional[int] = None

    class Config:
        from_attributes = True


# --- Match Schemas ---
class MatchOut(BaseModel):
    id: int
    group_name: str
    datetime: str
    stadium: Optional[str]
    home_team: TeamOut
    away_team: TeamOut
    is_brazil: bool
    result: Optional[ResultOut] = None

    class Config:
        from_attributes = True


# --- Prediction Schemas ---
class PredictionItem(BaseModel):
    match_id: int
    home_score: Optional[int] = None
    away_score: Optional[int] = None

    @field_validator("home_score", "away_score")
    @classmethod
    def check_score(cls, v):
        if v is not None and v < 0:
            raise ValueError("O placar não pode ser negativo.")
        return v

class PredictionSaveRequest(BaseModel):
    predictions: List[PredictionItem]

class PredictionOut(BaseModel):
    id: int
    match_id: int
    home_score: Optional[int] = None
    away_score: Optional[int] = None

    class Config:
        from_attributes = True


# --- Settings Schemas ---
class SettingOut(BaseModel):
    predictions_locked: bool
    prediction_deadline: str

    class Config:
        from_attributes = True

class SettingUpdate(BaseModel):
    predictions_locked: Optional[bool] = None
    prediction_deadline: Optional[str] = None


# --- Standings & Stats Schemas ---
class StandingRow(BaseModel):
    position: int
    name: str
    points: int
    exact_scores: int
    draws: int
    winner_scores: int
    loser_scores: int
    only_winner: int = 0
    tie_breaker_note: Optional[str] = None

class AdminStats(BaseModel):
    total_users: int
    total_predictions: int
    predictions_locked: bool
    prediction_deadline: str
