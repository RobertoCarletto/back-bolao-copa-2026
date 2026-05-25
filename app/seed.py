import os
import zipfile
import xml.etree.ElementTree as ET
import urllib.request
from sqlalchemy.orm import Session
from app.database import engine, Base, SessionLocal
from app.models import User, Team, Match, Setting
from app.auth import get_password_hash

# 48 teams mapped to their flagcdn country codes
TEAM_MAP = {
    'Alemanha': 'de',
    'Argentina': 'ar',
    'Argélia': 'dz',
    'Arábia Saudita': 'sa',
    'Austrália': 'au',
    'Brasil': 'br',
    'Bélgica': 'be',
    'Bósnia e Herzegovina': 'ba',
    'Cabo Verde': 'cv',
    'Canadá': 'ca',
    'Catar': 'qa',
    'Colômbia': 'co',
    'Coreia do Sul': 'kr',
    'Costa do Marfim': 'ci',
    'Croácia': 'hr',
    'Curaçao': 'cw',
    'Egito': 'eg',
    'Equador': 'ec',
    'Escócia': 'gb-sct',
    'Espanha': 'es',
    'Estados Unidos': 'us',
    'França': 'fr',
    'Gana': 'gh',
    'Haiti': 'ht',
    'Holanda': 'nl',
    'Inglaterra': 'gb-eng',
    'Iraque': 'iq',
    'Irã': 'ir',
    'Japão': 'jp',
    'Jordânia': 'jo',
    'Marrocos': 'ma',
    'México': 'mx',
    'Noruega': 'no',
    'Nova Zelândia': 'nz',
    'Panamá': 'pa',
    'Paraguai': 'py',
    'Portugal': 'pt',
    'R. D. do Congo': 'cd',
    'República Tcheca': 'cz',
    'Senegal': 'sn',
    'Suécia': 'se',
    'Suíça': 'ch',
    'Tunísia': 'tn',
    'Turquia': 'tr',
    'Uruguai': 'uy',
    'Uzbequistão': 'uz',
    'África do Sul': 'za',
    'Áustria': 'at'
}

def parse_excel_date_time(date_str: str, time_str: str) -> str:
    """
    Parses date (e.g. '11 JUN') and time (e.g. '16H', '20H30') and returns ISO 8601 string:
    '2026-06-XXTXX:XX:00'
    """
    # June is 6
    day_part = date_str.split()[0]
    day = int(day_part)
    
    if 'H30' in time_str:
        hour = int(time_str.replace('H30', ''))
        minute = 30
    else:
        hour = int(time_str.replace('H', ''))
        minute = 0
        
    return f"2026-06-{day:02d}T{hour:02d}:{minute:02d}:00"

def download_flag(code: str, filename: str):
    """
    Downloads flag SVG from flagcdn to the frontend public flags folder.
    """
    target_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "flags"))
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, filename)
    
    # If file already exists, don't download it again
    if os.path.exists(target_path):
        return

    url = f"https://flagcdn.com/{code}.svg"
    try:
        req = urllib.request.Request(
            url, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req) as response:
            with open(target_path, 'wb') as out_file:
                out_file.write(response.read())
        print(f"Downloaded flag: {filename} ({code})")
    except Exception as e:
        print(f"Warning: Failed to download flag for {code} ({url}): {e}")

def seed_db():
    print("Starting database seed...")
    Base.metadata.create_all(bind=engine)
    db: Session = SessionLocal()
    
    try:
        # 1. Seed Settings
        setting = db.query(Setting).first()
        if not setting:
            setting = Setting(
                predictions_locked=False,
                prediction_deadline="2026-06-07T17:00:00"
            )
            db.add(setting)
            db.commit()
            print("Settings seeded.")
        else:
            print("Settings already exist.")

        # 2. Seed Admin User
        admin = db.query(User).filter(User.email == "marcelocarletto@gmail.com").first()
        if not admin:
            admin = User(
                name="Marcelo",
                email="marcelocarletto@gmail.com",
                password_hash=get_password_hash("VASCO"),
                is_admin=True
            )
            db.add(admin)
            db.commit()
            print("Admin user Marcelo created.")
        else:
            print("Admin user already exists.")

        # 3. Read spreadsheet
        excel_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tabela_jogos_bolao_copa_2026.xlsx"))
        if not os.path.exists(excel_path):
            excel_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "tabela_jogos_bolao_copa_2026.xlsx"))
            
        if not os.path.exists(excel_path):
            print(f"Error: Excel file not found at {excel_path}")
            return

        print(f"Reading excel sheet from {excel_path}...")
        with zipfile.ZipFile(excel_path) as z:
            strings = []
            try:
                with z.open('xl/sharedStrings.xml') as f:
                    tree = ET.parse(f)
                    for el in tree.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t'):
                        strings.append(el.text)
            except Exception as e:
                print("Note: sharedStrings.xml not found or empty:", e)
            
            with z.open('xl/worksheets/sheet1.xml') as f:
                tree = ET.parse(f)
                root = tree.getroot()
                ns = {'ns': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
                sheet_data = root.find('ns:sheetData', ns)
                
                rows = []
                for r in sheet_data.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row'):
                    row_vals = []
                    for c in r.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c'):
                        v_el = c.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v')
                        if v_el is not None:
                            val = v_el.text
                            t = c.get('t')
                            if t == 's':
                                val = strings[int(val)]
                            row_vals.append(val)
                        else:
                            row_vals.append(None)
                    rows.append(row_vals)

        # First row is header
        headers = rows[0]
        data_rows = rows[1:]
        print(f"Parsed {len(data_rows)} data rows from spreadsheet.")

        # 4. Seed Teams & Matches
        teams_cache = {}
        
        # Load existing teams into cache
        for t in db.query(Team).all():
            teams_cache[t.name] = t

        matches_count = 0
        teams_count = 0

        for idx, row in enumerate(data_rows):
            if not row or len(row) < 10 or row[1] is None:
                continue
            
            # Row index matches:
            # 0: Grupo, 1: Jogo, 2: Cidade/Estádio, 3: Horário, 4: Data, 5: Seleção A, 6: Seleção B, 7: Brasil?, 8: Flag A, 9: Flag B
            group_name = str(row[0]).strip()
            match_num = int(row[1])
            # Fix spreadsheet typo: Match 26 is duplicated in Group B, and Match 28 is missing.
            if group_name == "B" and match_num == 26:
                match_num = 28
            stadium = str(row[2]).strip() if row[2] else None
            time_str = str(row[3]).strip()
            date_str = str(row[4]).strip()
            team_a_name = str(row[5]).strip()
            team_b_name = str(row[6]).strip()
            is_br_str = str(row[7]).strip()
            flag_a_suggested = str(row[8]).strip()
            flag_b_suggested = str(row[9]).strip()

            is_brazil = (is_br_str.lower() in ["sim", "yes", "true"]) or (team_a_name == "Brasil") or (team_b_name == "Brasil")

            # Create team A if needed
            if team_a_name not in teams_cache:
                code = TEAM_MAP.get(team_a_name, "xx")
                flag_path = f"/flags/{flag_a_suggested}"
                new_team = Team(name=team_a_name, code=code, flag_path=flag_path)
                db.add(new_team)
                db.flush()
                teams_cache[team_a_name] = new_team
                teams_count += 1
                # Download flag
                download_flag(code, flag_a_suggested)

            # Create team B if needed
            if team_b_name not in teams_cache:
                code = TEAM_MAP.get(team_b_name, "xx")
                flag_path = f"/flags/{flag_b_suggested}"
                new_team = Team(name=team_b_name, code=code, flag_path=flag_path)
                db.add(new_team)
                db.flush()
                teams_cache[team_b_name] = new_team
                teams_count += 1
                # Download flag
                download_flag(code, flag_b_suggested)

            team_a = teams_cache[team_a_name]
            team_b = teams_cache[team_b_name]

            # Parse datetime
            match_datetime_iso = parse_excel_date_time(date_str, time_str)

            # Check if match exists
            match = db.query(Match).filter(Match.id == match_num).first()
            if not match:
                match = Match(
                    id=match_num,
                    group_name=group_name,
                    datetime=match_datetime_iso,
                    stadium=stadium,
                    home_team_id=team_a.id,
                    away_team_id=team_b.id,
                    is_brazil=is_brazil
                )
                db.add(match)
                matches_count += 1
            else:
                # Update details if needed
                match.group_name = group_name
                match.datetime = match_datetime_iso
                match.stadium = stadium
                match.home_team_id = team_a.id
                match.away_team_id = team_b.id
                match.is_brazil = is_brazil

        db.commit()
        print(f"Database seed complete: Created {teams_count} teams, seeded {matches_count} matches.")

    except Exception as e:
        db.rollback()
        print("Error during seed:", e)
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
