from flask import Flask, render_template, render_template_string, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = 'kd_shuttle_fixed_secret'

BUS_SCHEDULES = {
    "양주역 노선": ["08:30", "08:50", "09:10", "09:30", "13:00", "15:00", "17:00"],
    "도봉산역 노선": ["08:40", "09:00", "09:20", "13:30", "16:30"],
    "의정부 중앙역 노선": ["08:50", "09:30", "10:00", "14:00", "18:00"]
}

def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            password TEXT NOT NULL,
            noshow_count INTEGER DEFAULT 0,
            is_banned INTEGER DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS seat_reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            route_name TEXT,
            bus_time TEXT,
            seat_number INTEGER,
            student_id TEXT,
            UNIQUE(route_name, bus_time, seat_number)
        )
    ''')
    conn.commit()
    conn.close()

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        student_id = request.form['student_id']
        name = request.form['name']
        password = request.form['password']
        
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        try:
            cursor.execute('INSERT INTO students (student_id, name, password) VALUES (?, ?, ?)',
                           (student_id, name, password))
            conn.commit()
            flash('회원가입이 완료되었습니다. 로그인해주세요.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('이미 존재하는 학번입니다.', 'error')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        student_id = request.form['student_id']
        password = request.form['password']
        
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM students WHERE student_id = ? AND password = ?', (student_id, password))
        student = cursor.fetchone()
        conn.close()
        
        if student:
            if student[4] == 1:
                flash('노쇼 4회 누적으로 인해 서비스 이용이 일시 정지되었습니다.', 'error')
                return redirect(url_for('login'))
                
            session['student_id'] = student[0]
            session['name'] = student[1]
            return redirect(url_for('index'))
        else:
            flash('학번 또는 비밀번호가 일치하지 않습니다.', 'error')
    return render_template('login.html')

@app.route('/')
def index():
    if 'student_id' not in session:
        return redirect(url_for('login'))
    
    student_id = session['student_id']
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    
    cursor.execute('SELECT route_name, bus_time, seat_number FROM seat_reservations')
    all_reservations = cursor.fetchall()
    
    cursor.execute('SELECT id, route_name, bus_time, seat_number FROM seat_reservations WHERE student_id = ?', (student_id,))
    raw_my_reservations = cursor.fetchall()
    conn.close()
    
    # 탑승 시간이 지난 예약은 학생의 '나의 예약 현황'에서 숨기기 위한 필터링
    now = datetime.now()
    my_reservations = []
    for res in raw_my_reservations:
        res_id, route_name, bus_time, seat_number = res
        try:
            bus_hour, bus_minute = map(int, bus_time.split(':'))
            bus_datetime = now.replace(hour=bus_hour, minute=bus_minute, second=0, microsecond=0)
            # 현재 시간보다 버스 출발 시간이 같거나 미래인 경우에만 사용자 화면에 표시
            if now <= bus_datetime:
                my_reservations.append(res)
        except Exception:
            my_reservations.append(res)
    
    booked_map = {}
    for res in all_reservations:
        key = f"{res[0]}_{res[1]}"
        if key not in booked_map:
            booked_map[key] = []
        booked_map[key].append(int(res[2]))
        
    return render_template('index.html', 
                           name=session['name'], 
                           student_id=session['student_id'], 
                           schedules=BUS_SCHEDULES,
                           booked_map=booked_map,
                           my_reservations=my_reservations)

@app.route('/reserve_seat', methods=['POST'])
def reserve_seat():
    if 'student_id' not in session:
        return redirect(url_for('login'))
    
    student_id = session['student_id']
    route_name = request.form['route_name']
    bus_time = request.form['bus_time']
    
    try:
        now = datetime.now()
        bus_hour, bus_minute = map(int, bus_time.split(':'))
        bus_datetime = now.replace(hour=bus_hour, minute=bus_minute, second=0, microsecond=0)
        open_datetime = bus_datetime - timedelta(hours=12)
        
        if now < open_datetime:
            open_time_str = open_datetime.strftime('%H:%M')
            flash(f'아직 예약 오픈 시간이 아닙니다. 해당 노선은 출발 12시간 전인 {open_time_str}부터 예약할 수 있습니다.', 'error')
            return redirect(url_for('index'))
            
        if now > bus_datetime:
            open_time_str = open_datetime.strftime('%H:%M')
            flash(f'시간이 지난 건 이미 지난 시간입니다. 다음날 노선 예약 가능 시간은 출발 시간 12시간 전인 {open_time_str} 입니다.', 'error')
            return redirect(url_for('index'))
    except Exception:
        pass

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    
    cursor.execute('SELECT id FROM seat_reservations WHERE route_name = ? AND bus_time = ? AND student_id = ?', 
                   (route_name, bus_time, student_id))
    if cursor.fetchone():
        flash('이미 해당 시간대에 예약한 내역이 있습니다.', 'error')
        conn.close()
        return redirect(url_for('index'))

    cursor.execute('SELECT seat_number FROM seat_reservations WHERE route_name = ? AND bus_time = ?', (route_name, bus_time))
    booked_seats = [row[0] for row in cursor.fetchall()]
    
    next_seat = None
    for i in range(1, 42):
        if i not in booked_seats:
            next_seat = i
            break
            
    if next_seat is None:
        flash('해당 버스 좌석이 모두 마감되었습니다!', 'error')
    else:
        try:
            cursor.execute('INSERT INTO seat_reservations (route_name, bus_time, seat_number, student_id) VALUES (?, ?, ?, ?)',
                           (route_name, bus_time, next_seat, student_id))
            conn.commit()
            flash(f'[{route_name} - {bus_time}] {next_seat}번 좌석 자동 예약 완료!', 'success')
        except sqlite3.IntegrityError:
            flash('예약 중 오류가 발생했습니다.', 'error')
            
    conn.close()
    return redirect(url_for('index'))

@app.route('/cancel_seat/<int:res_id>')
def cancel_seat(res_id):
    if 'student_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    
    cursor.execute('SELECT route_name, bus_time FROM seat_reservations WHERE id = ? AND student_id = ?', 
                   (res_id, session['student_id']))
    reservation = cursor.fetchone()
    
    if not reservation:
        conn.close()
        flash('존재하지 않거나 권한이 없는 예약 내역입니다.', 'error')
        return redirect(url_for('index'))
        
    route_name, bus_time = reservation
    
    try:
        now = datetime.now()
        bus_hour, bus_minute = map(int, bus_time.split(':'))
        bus_datetime = now.replace(hour=bus_hour, minute=bus_minute, second=0, microsecond=0)
        
        if now >= bus_datetime - timedelta(minutes=10):
            flash('출발 10분 전까지만 취소할 수 있습니다.', 'error')
            conn.close()
            return redirect(url_for('index'))
    except Exception:
        pass

    cursor.execute('DELETE FROM seat_reservations WHERE id = ? AND student_id = ?', (res_id, session['student_id']))
    conn.commit()
    conn.close()
    
    flash('예약이 취소되었습니다.', 'success')
    return redirect(url_for('index'))

@app.route('/admin')
def admin_page():
    # 관리자 페이지: 모든 계정의 예약 히스토리 조회
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT sr.id, sr.student_id, s.name, sr.route_name, sr.bus_time, sr.seat_number 
        FROM seat_reservations sr
        JOIN students s ON sr.student_id = s.student_id
        ORDER BY sr.id DESC
    ''')
    reservations = cursor.fetchall()
    conn.close()
    
    admin_html = '''
    <!DOCTYPE html>
    <html lang="ko">
    <head>
        <meta charset="UTF-8">
        <title>관리자 페이지 - 예약 히스토리</title>
        <style>
            body { font-family: 'Malgun Gothic', sans-serif; background: #f4f6f9; padding: 40px; display: flex; justify-content: center; }
            .container { background: white; padding: 30px; border-radius: 12px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); width: 850px; }
            h2 { color: #1b365d; border-bottom: 2px solid #1b365d; padding-bottom: 10px; margin-top: 0; }
            table { width: 100%; border-collapse: collapse; margin-top: 20px; font-size: 10pt; }
            th, td { border: 1px solid #ddd; padding: 10px; text-align: center; }
            th { background: #28527a; color: white; }
            .back-btn { display: inline-block; margin-top: 20px; padding: 10px 20px; background: #28527a; color: white; text-decoration: none; border-radius: 6px; font-weight: bold; }
            .back-btn:hover { background: #1b365d; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>📊 관리자 페이지 - 전체 계정 예약 기록</h2>
            <table>
                <tr>
                    <th>기록 ID</th>
                    <th>학번</th>
                    <th>이름</th>
                    <th>노선 이름</th>
                    <th>출발 시간</th>
                    <th>배정 좌석</th>
                </tr>
                {% for r in reservations %}
                <tr>
                    <td>{{ r[0] }}</td>
                    <td>{{ r[1] }}</td>
                    <td>{{ r[2] }}</td>
                    <td>{{ r[3] }}</td>
                    <td>{{ r[4] }}</td>
                    <td><strong>{{ r[5] }}번</strong></td>
                </tr>
                {% endfor %}
            </table>
            <a href="{{ url_for('index') }}" class="back-btn">메인 화면으로 돌아가기</a>
        </div>
    </body>
    </html>
    '''
    return render_template_string(admin_html, reservations=reservations)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)