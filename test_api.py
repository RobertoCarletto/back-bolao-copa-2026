import urllib.request
import json
import sys

BASE_URL = 'http://localhost:8000'

def api(method, path, data=None, token=None):
    req = urllib.request.Request(f'{BASE_URL}{path}')
    req.method = method
    if data is not None:
        req.add_header('Content-Type', 'application/json')
        req.data = json.dumps(data).encode('utf-8')
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    try:
        with urllib.request.urlopen(req) as r:
            content_type = r.headers.get('Content-Type', '')
            if 'text/csv' in content_type:
                return r.read().decode('utf-8-sig'), r.status
            return json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read()), e.code
        except:
            return e.read(), e.code

errors = []

# 1. Test admin login
print('=== Test 1: Admin Login ===')
data, status = api('POST', '/auth/login', {'email': 'marcelocarletto@gmail.com', 'password': 'VASCO'})
admin_token = data.get('access_token')
print(f'Status: {status}, Token OK: {bool(admin_token)}')
if status != 200: errors.append('Admin login failed')

# 2. Get admin profile
print('\n=== Test 2: Admin Profile ===')
data, status = api('GET', '/auth/me', token=admin_token)
print(f'Status: {status}, Name: {data.get("name")}, is_admin: {data.get("is_admin")}')
if not data.get('is_admin'): errors.append('Admin profile wrong')

# 3. Get admin stats (initial, should show 0 predictions)
print('\n=== Test 3: Admin Stats ===')
data, status = api('GET', '/admin/stats', token=admin_token)
print(f'Status: {status}, Stats: {data}')
if status != 200: errors.append('Admin stats failed')

# 4. Register regular user
print('\n=== Test 4: Register User ===')
data, status = api('POST', '/auth/register', {'name': 'Joao da Silva', 'email': 'joao@teste.com', 'password': '12345'})
print(f'Status: {status}, Response: {data}')
if status not in [200, 201, 400]: errors.append('Register failed')

# 5. User login
print('\n=== Test 5: User Login ===')
data, status = api('POST', '/auth/login', {'email': 'joao@teste.com', 'password': '12345'})
user_token = data.get('access_token')
print(f'Status: {status}, Token OK: {bool(user_token)}')
if status != 200: errors.append('User login failed')

# 6. Get matches
print('\n=== Test 6: Get Matches ===')
data, status = api('GET', '/matches', token=user_token)
print(f'Status: {status}, Count: {len(data)}')
if len(data) > 0:
    m = data[0]
    print(f'Match #{m["id"]}: {m["home_team"]["name"]} vs {m["away_team"]["name"]}')
    print(f'  Group: {m["group_name"]}, Date: {m["datetime"]}')
    print(f'  Home flag: {m["home_team"]["flag_path"]}')
if len(data) != 72: errors.append(f'Expected 72 matches, got {len(data)}')

# 7. Check predictions status
print('\n=== Test 7: Predictions Status ===')
data, status = api('GET', '/predictions/status', token=user_token)
print(f'Status: {status}, Locked: {data.get("predictions_locked")}, Deadline: {data.get("prediction_deadline")}')
if status != 200: errors.append('Predictions status failed')

# 8. Save predictions
print('\n=== Test 8: Save Predictions ===')
data, status = api('POST', '/predictions/save-all', {
    'predictions': [
        {'match_id': 1, 'home_score': 2, 'away_score': 1},
        {'match_id': 2, 'home_score': 0, 'away_score': 0}
    ]
}, token=user_token)
print(f'Status: {status}, Response: {data}')
if status != 200: errors.append('Save predictions failed')

# 9. Get my predictions
print('\n=== Test 9: My Predictions ===')
data, status = api('GET', '/predictions/me', token=user_token)
print(f'Status: {status}, Count: {len(data)}')
if len(data) < 2: errors.append('Expected at least 2 predictions')

# 10. Admin adds result for match 1
print('\n=== Test 10: Admin Enter Result ===')
data, status = api('PUT', '/admin/matches/1/result', {'home_score': 2, 'away_score': 1}, token=admin_token)
print(f'Status: {status}, Result: {data}')
if status != 200: errors.append('Admin result entry failed')

# 11. Get standings (should show user with points now)
print('\n=== Test 11: Standings ===')
data, status = api('GET', '/standings', token=user_token)
print(f'Status: {status}, Rows: {len(data)}')
if len(data) > 0:
    print(f'  Leader: {data[0]["name"]} - {data[0]["points"]} pts (exact: {data[0]["exact_scores"]}, draw: {data[0]["draws"]}, winner: {data[0]["winner_scores"]}, loser: {data[0]["loser_scores"]}, only_winner: {data[0]["only_winner"]})')
if status != 200: errors.append('Standings failed')

# 12. Admin lock predictions
print('\n=== Test 12: Lock Predictions ===')
data, status = api('PUT', '/admin/settings/lock', token=admin_token)
print(f'Status: {status}, Locked: {data.get("predictions_locked")}')

# 13. User tries to save when locked (should fail)
print('\n=== Test 13: Blocked Save (expected 403) ===')
data, status = api('POST', '/predictions/save-all', {
    'predictions': [{'match_id': 3, 'home_score': 1, 'away_score': 0}]
}, token=user_token)
print(f'Status: {status} (expected 403), Detail: {data.get("detail")}')
if status != 403: errors.append('Lock blocking failed - allowed save when locked!')

# 14. Admin unlock
print('\n=== Test 14: Unlock Predictions ===')
data, status = api('PUT', '/admin/settings/unlock', token=admin_token)
print(f'Status: {status}, Locked: {data.get("predictions_locked")}')

# 15. Standings Filtered by Date
print('\n=== Test 15: Standings Filtered by Date ===')
# Match #1 is on 2026-06-11
data_date_match, status_date_match = api('GET', '/standings?date=2026-06-11', token=user_token)
data_date_other, status_date_other = api('GET', '/standings?date=2026-06-12', token=user_token)
print(f'Status 2026-06-11: {status_date_match}, Leader points: {data_date_match[0]["points"] if data_date_match else 0}')
print(f'Status 2026-06-12: {status_date_other}, Leader points: {data_date_other[0]["points"] if data_date_other else 0}')
if status_date_match != 200 or status_date_other != 200:
    errors.append('Standings date filtering API failed')
if data_date_match[0]["points"] != 5:
    errors.append(f'Expected 5 points on 2026-06-11, got {data_date_match[0]["points"]}')
if data_date_other[0]["points"] != 0:
    errors.append(f'Expected 0 points on 2026-06-12, got {data_date_other[0]["points"]}')

# 16. Admin deletes result for match 1
print('\n=== Test 16: Admin Delete Result ===')
data, status = api('DELETE', '/admin/matches/1/result', token=admin_token)
print(f'Status: {status}, Response: {data}')
if status != 200: errors.append('Admin result delete failed')

# Verify standings points went back to 0
data_std, status_std = api('GET', '/standings', token=user_token)
print(f'Standings points after delete: {data_std[0]["points"]} pts')
if data_std[0]["points"] != 0:
    errors.append(f'Expected points to revert to 0, but they are {data_std[0]["points"]}')

# 17. User clears a prediction (sets home/away score to null)
print('\n=== Test 17: User Clear Prediction ===')
data, status = api('POST', '/predictions/save-all', {
    'predictions': [
        {'match_id': 1, 'home_score': None, 'away_score': None}
    ]
}, token=user_token)
print(f'Status: {status}, Response: {data}')
if status != 200: errors.append('Saving nullable predictions failed')

# Verify prediction is null in DB
data_preds, status_preds = api('GET', '/predictions/me', token=user_token)
pred1 = next((p for p in data_preds if p['match_id'] == 1), None)
print(f'Prediction match 1: home_score={pred1.get("home_score")}, away_score={pred1.get("away_score")}')
if pred1.get('home_score') is not None or pred1.get('away_score') is not None:
    errors.append('Prediction did not clear to null')

# 18. Export standings to CSV
print('\n=== Test 18: Export Standings CSV ===')
csv_content, status_csv = api('GET', '/admin/standings/export', token=admin_token)
header_to_print = csv_content.splitlines()[0] if csv_content else "None"
if header_to_print.startswith('\ufeff'):
    header_to_print = header_to_print[1:]
print(f'CSV Status: {status_csv}, CSV Header: {header_to_print}')
if status_csv != 200 or not csv_content.startswith('\ufeffPosição;Nome;Pontos'):
    errors.append(f'Export standings CSV failed.')

# Summary
print('\n' + '='*40)
if errors:
    print(f'FAILED - {len(errors)} error(s):')
    for e in errors:
        print(f'  - {e}')
    sys.exit(1)
else:
    print('All 18 tests PASSED!')
