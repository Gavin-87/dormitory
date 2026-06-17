"""
宿舍管理系统 - app.py

类比图书信息管理系统：
  房间管理 ← 图书管理
  学生管理 ← 读者管理
  入住     ← 借阅
  退宿     ← 归还
  床位     ← 借阅名额

运行方式：
  pip install flask
  python app.py

然后在浏览器打开 http://localhost:5000
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
import os
from db import get_db, init_db

app = Flask(__name__)
app.secret_key = 'dormitory-secret-key'  # Flask flash 消息需要


# ============================================================
# 工具函数
# ============================================================

def dict_from_row(row):
    """将 sqlite3.Row 对象转为普通字典，方便 JSON 序列化"""
    if row is None:
        return None
    return dict(row)


# ============================================================
# 首页 - 仪表盘
# ============================================================

@app.route('/')
def index():
    """
    仪表盘页面：显示系统统计数据
    - 楼栋数、房间数、总床位、已住/空床位
    - 学生数、入住记录数
    - 入住率
    - 最近入住记录
    """
    db = get_db()

    # 统计楼栋数量
    building_count = db.execute('SELECT COUNT(*) as cnt FROM buildings').fetchone()['cnt']

    # 统计房间数量
    room_count = db.execute('SELECT COUNT(*) as cnt FROM dorm_rooms').fetchone()['cnt']

    # 统计总床位数和已住床位数
    bed_stats = db.execute('''
        SELECT
            COALESCE(SUM(capacity), 0) as total_beds,
            COALESCE(SUM(current_occupancy), 0) as occupied_beds
        FROM dorm_rooms
    ''').fetchone()

    total_beds = bed_stats['total_beds']
    occupied_beds = bed_stats['occupied_beds']
    available_beds = total_beds - occupied_beds

    # 统计学生数量
    student_count = db.execute('SELECT COUNT(*) as cnt FROM students').fetchone()['cnt']

    # 统计入住记录
    accom_stats = db.execute('''
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as active_count
        FROM accommodations
    ''').fetchone()

    # 统计满员房间数
    full_room_count = db.execute(
        "SELECT COUNT(*) as cnt FROM dorm_rooms WHERE status = 'full'"
    ).fetchone()['cnt']

    # 入住率（百分比）
    occupancy_rate = round(occupied_beds / total_beds * 100, 1) if total_beds > 0 else 0

    # 最近 5 条入住记录（关联查询学生和房间信息）
    recent = db.execute('''
        SELECT a.*, s.name as student_name, s.student_no,
               r.room_number, b.name as building_name
        FROM accommodations a
        JOIN students s ON a.student_id = s.id
        JOIN dorm_rooms r ON a.room_id = r.id
        JOIN buildings b ON r.building_id = b.id
        ORDER BY a.created_at DESC
        LIMIT 5
    ''').fetchall()

    return render_template('index.html',
        building_count=building_count,
        room_count=room_count,
        total_beds=total_beds,
        occupied_beds=occupied_beds,
        available_beds=available_beds,
        student_count=student_count,
        accom_total=accom_stats['total'],
        active_accom=accom_stats['active_count'],
        full_room_count=full_room_count,
        occupancy_rate=occupancy_rate,
        recent=recent
    )


# ============================================================
# 楼栋管理
# ============================================================

@app.route('/buildings')
def buildings():
    """楼栋列表页面"""
    db = get_db()

    # 查询所有楼栋，并统计每栋楼的房间数和入住率
    buildings = db.execute('''
        SELECT b.*,
               COUNT(r.id) as room_count,
               COALESCE(SUM(r.capacity), 0) as total_beds,
               COALESCE(SUM(r.current_occupancy), 0) as occupied_beds
        FROM buildings b
        LEFT JOIN dorm_rooms r ON b.id = r.building_id
        GROUP BY b.id
        ORDER BY b.id
    ''').fetchall()

    return render_template('buildings.html', buildings=buildings)


@app.route('/buildings/add', methods=['POST'])
def add_building():
    """新增楼栋"""
    name = request.form.get('name')
    floors = request.form.get('floors')
    gender_type = request.form.get('gender_type')

    if not name or not floors or not gender_type:
        flash('请填写完整信息', 'error')
        return redirect(url_for('buildings'))

    db = get_db()
    db.execute(
        'INSERT INTO buildings (name, floors, gender_type) VALUES (?, ?, ?)',
        (name, int(floors), gender_type)
    )
    db.commit()
    flash('楼栋添加成功', 'success')
    return redirect(url_for('buildings'))


@app.route('/buildings/edit/<int:id>', methods=['POST'])
def edit_building(id):
    """编辑楼栋"""
    name = request.form.get('name')
    floors = request.form.get('floors')
    gender_type = request.form.get('gender_type')

    db = get_db()
    db.execute(
        'UPDATE buildings SET name=?, floors=?, gender_type=? WHERE id=?',
        (name, int(floors), gender_type, id)
    )
    db.commit()
    flash('楼栋修改成功', 'success')
    return redirect(url_for('buildings'))


@app.route('/buildings/delete/<int:id>', methods=['POST'])
def delete_building(id):
    """删除楼栋（如果下面有房间则不允许删除）"""
    db = get_db()

    # 检查是否还有房间关联
    room_count = db.execute(
        'SELECT COUNT(*) as cnt FROM dorm_rooms WHERE building_id=?', (id,)
    ).fetchone()['cnt']

    if room_count > 0:
        flash('该楼栋下还有房间，无法删除', 'error')
        return redirect(url_for('buildings'))

    db.execute('DELETE FROM buildings WHERE id=?', (id,))
    db.commit()
    flash('楼栋删除成功', 'success')
    return redirect(url_for('buildings'))


# ============================================================
# 房间管理（类比图书管理）
# ============================================================

@app.route('/rooms')
def rooms():
    """房间列表页面，支持按楼栋和状态筛选"""
    db = get_db()

    building_id = request.args.get('building_id', '')
    status = request.args.get('status', '')

    # 构建查询条件
    conditions = []
    params = []

    if building_id:
        conditions.append('r.building_id = ?')
        params.append(int(building_id))
    if status:
        conditions.append('r.status = ?')
        params.append(status)

    where_clause = (' WHERE ' + ' AND '.join(conditions)) if conditions else ''

    # 查询房间列表（关联楼栋名称）
    rooms = db.execute(f'''
        SELECT r.*, b.name as building_name
        FROM dorm_rooms r
        JOIN buildings b ON r.building_id = b.id
        {where_clause}
        ORDER BY b.id, r.floor, r.room_number
    ''', params).fetchall()

    # 查询所有楼栋（用于筛选下拉框）
    all_buildings = db.execute('SELECT * FROM buildings ORDER BY id').fetchall()

    return render_template('rooms.html',
        rooms=rooms,
        all_buildings=all_buildings,
        selected_building=building_id,
        selected_status=status
    )


@app.route('/rooms/add', methods=['POST'])
def add_room():
    """新增房间"""
    building_id = request.form.get('building_id')
    room_number = request.form.get('room_number')
    floor = request.form.get('floor')
    capacity = request.form.get('capacity', 4)

    db = get_db()
    db.execute(
        'INSERT INTO dorm_rooms (building_id, room_number, floor, capacity, current_occupancy, status) VALUES (?, ?, ?, ?, 0, ?)',
        (int(building_id), room_number, int(floor), int(capacity), 'available')
    )
    db.commit()
    flash('房间添加成功', 'success')
    return redirect(url_for('rooms'))


@app.route('/rooms/edit/<int:id>', methods=['POST'])
def edit_room(id):
    """编辑房间"""
    building_id = request.form.get('building_id')
    room_number = request.form.get('room_number')
    floor = request.form.get('floor')
    capacity = request.form.get('capacity')
    status = request.form.get('status')

    db = get_db()
    db.execute(
        'UPDATE dorm_rooms SET building_id=?, room_number=?, floor=?, capacity=?, status=? WHERE id=?',
        (int(building_id), room_number, int(floor), int(capacity), status, id)
    )
    db.commit()
    flash('房间修改成功', 'success')
    return redirect(url_for('rooms'))


@app.route('/rooms/delete/<int:id>', methods=['POST'])
def delete_room(id):
    """删除房间（如果有人入住则不允许删除）"""
    db = get_db()

    # 检查是否还有入住记录
    accom_count = db.execute(
        "SELECT COUNT(*) as cnt FROM accommodations WHERE room_id=? AND status='active'", (id,)
    ).fetchone()['cnt']

    if accom_count > 0:
        flash('该房间还有学生入住，无法删除', 'error')
        return redirect(url_for('rooms'))

    db.execute('DELETE FROM dorm_rooms WHERE id=?', (id,))
    db.commit()
    flash('房间删除成功', 'success')
    return redirect(url_for('rooms'))


# ============================================================
# 学生管理（类比读者管理）
# ============================================================

@app.route('/students')
def students():
    """学生列表页面，支持搜索和筛选"""
    db = get_db()

    keyword = request.args.get('keyword', '')
    department = request.args.get('department', '')
    status = request.args.get('status', '')

    # 构建查询条件
    conditions = []
    params = []

    if keyword:
        # 按姓名或学号搜索（模糊匹配）
        conditions.append('(s.name LIKE ? OR s.student_no LIKE ?)')
        params.extend([f'%{keyword}%', f'%{keyword}%'])
    if department:
        conditions.append('s.department = ?')
        params.append(department)
    if status:
        conditions.append('s.status = ?')
        params.append(status)

    where_clause = (' WHERE ' + ' AND '.join(conditions)) if conditions else ''

    students = db.execute(f'''
        SELECT s.*,
               COUNT(CASE WHEN a.status = 'active' THEN 1 END) as active_accom
        FROM students s
        LEFT JOIN accommodations a ON s.id = a.student_id
        {where_clause}
        GROUP BY s.id
        ORDER BY s.student_no
    ''', params).fetchall()

    # 查询所有院系（用于筛选下拉框）
    departments = db.execute(
        'SELECT DISTINCT department FROM students ORDER BY department'
    ).fetchall()

    return render_template('students.html',
        students=students,
        departments=departments,
        keyword=keyword,
        selected_department=department,
        selected_status=status
    )


@app.route('/students/add', methods=['POST'])
def add_student():
    """新增学生"""
    student_no = request.form.get('student_no')
    name = request.form.get('name')
    gender = request.form.get('gender')
    department = request.form.get('department')
    class_name = request.form.get('class_name')
    phone = request.form.get('phone')
    email = request.form.get('email')

    db = get_db()

    # 检查学号是否重复
    exists = db.execute(
        'SELECT id FROM students WHERE student_no=?', (student_no,)
    ).fetchone()

    if exists:
        flash('学号已存在', 'error')
        return redirect(url_for('students'))

    db.execute(
        'INSERT INTO students (student_no, name, gender, department, class_name, phone, email) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (student_no, name, gender, department, class_name, phone, email)
    )
    db.commit()
    flash('学生添加成功', 'success')
    return redirect(url_for('students'))


@app.route('/students/edit/<int:id>', methods=['POST'])
def edit_student(id):
    """编辑学生信息"""
    student_no = request.form.get('student_no')
    name = request.form.get('name')
    gender = request.form.get('gender')
    department = request.form.get('department')
    class_name = request.form.get('class_name')
    phone = request.form.get('phone')
    email = request.form.get('email')
    status = request.form.get('status')

    db = get_db()
    db.execute(
        'UPDATE students SET student_no=?, name=?, gender=?, department=?, class_name=?, phone=?, email=?, status=? WHERE id=?',
        (student_no, name, gender, department, class_name, phone, email, status, id)
    )
    db.commit()
    flash('学生信息修改成功', 'success')
    return redirect(url_for('students'))


@app.route('/students/delete/<int:id>', methods=['POST'])
def delete_student(id):
    """删除学生（如果正在入住则不允许删除）"""
    db = get_db()

    accom_count = db.execute(
        "SELECT COUNT(*) as cnt FROM accommodations WHERE student_id=? AND status='active'", (id,)
    ).fetchone()['cnt']

    if accom_count > 0:
        flash('该学生正在入住中，请先办理退宿', 'error')
        return redirect(url_for('students'))

    db.execute('DELETE FROM students WHERE id=?', (id,))
    db.commit()
    flash('学生删除成功', 'success')
    return redirect(url_for('students'))


# ============================================================
# 入住管理（类比借阅管理）
# ============================================================

@app.route('/accommodations')
def accommodations():
    """入住记录列表，支持按状态筛选"""
    db = get_db()

    status = request.args.get('status', '')

    conditions = []
    params = []

    if status:
        conditions.append('a.status = ?')
        params.append(status)

    where_clause = (' WHERE ' + ' AND '.join(conditions)) if conditions else ''

    records = db.execute(f'''
        SELECT a.*, s.name as student_name, s.student_no, s.gender, s.department,
               r.room_number, b.name as building_name, b.gender_type as building_gender
        FROM accommodations a
        JOIN students s ON a.student_id = s.id
        JOIN dorm_rooms r ON a.room_id = r.id
        JOIN buildings b ON r.building_id = b.id
        {where_clause}
        ORDER BY a.created_at DESC
    ''', params).fetchall()

    # 查询所有学生（用于入住表单下拉框）
    all_students = db.execute(
        "SELECT * FROM students WHERE status = 'active' ORDER BY student_no"
    ).fetchall()

    # 查询所有有空位的房间（用于入住表单下拉框）
    available_rooms = db.execute('''
        SELECT r.*, b.name as building_name, b.gender_type
        FROM dorm_rooms r
        JOIN buildings b ON r.building_id = b.id
        WHERE r.status != 'maintenance'
        ORDER BY b.id, r.room_number
    ''').fetchall()

    return render_template('accommodations.html',
        records=records,
        all_students=all_students,
        available_rooms=available_rooms,
        selected_status=status
    )


@app.route('/accommodations/check_in', methods=['POST'])
def check_in():
    """
    办理入住（类比图书借阅）

    校验流程（5步）：
    1. 参数完整性检查
    2. 重复入住检查（同一学生不能重复入住）
    3. 房间容量检查（是否已满）
    4. 床位占用检查（床位号是否已被占用）
    5. 性别匹配检查（男生住男生楼，女生住女生楼）
    """
    student_id = request.form.get('student_id')
    room_id = request.form.get('room_id')
    bed_no = request.form.get('bed_no')
    remark = request.form.get('remark', '')

    db = get_db()

    # 第1步：参数完整性检查
    if not student_id or not room_id or not bed_no:
        flash('请填写完整的入住信息', 'error')
        return redirect(url_for('accommodations'))

    student_id = int(student_id)
    room_id = int(room_id)
    bed_no = int(bed_no)

    # 第2步：重复入住检查
    existing = db.execute(
        "SELECT id FROM accommodations WHERE student_id=? AND status='active'",
        (student_id,)
    ).fetchone()
    if existing:
        flash('该学生已有入住记录，不能重复入住', 'error')
        return redirect(url_for('accommodations'))

    # 获取学生信息（需要性别用于第5步校验）
    student = db.execute('SELECT * FROM students WHERE id=?', (student_id,)).fetchone()

    # 获取房间信息（需要容量和楼栋性别用于第3、5步校验）
    room = db.execute('''
        SELECT r.*, b.gender_type as building_gender, b.name as building_name
        FROM dorm_rooms r
        JOIN buildings b ON r.building_id = b.id
        WHERE r.id=?
    ''', (room_id,)).fetchone()

    # 第3步：房间容量检查
    if room['current_occupancy'] >= room['capacity']:
        flash(f'{room["building_name"]} {room["room_number"]} 已满员，无法入住', 'error')
        return redirect(url_for('accommodations'))

    # 第4步：床位占用检查
    bed_occupied = db.execute(
        "SELECT id FROM accommodations WHERE room_id=? AND bed_no=? AND status='active'",
        (room_id, bed_no)
    ).fetchone()
    if bed_occupied:
        flash(f'床位 {bed_no} 已被占用，请选择其他床位', 'error')
        return redirect(url_for('accommodations'))

    # 第5步：性别匹配检查
    if room['building_gender'] != 'mixed' and student['gender'] != room['building_gender']:
        gender_map = {'male': '男', 'female': '女'}
        flash(f'性别不匹配：{room["building_name"]}是{gender_map.get(room["building_gender"], "")}生楼', 'error')
        return redirect(url_for('accommodations'))

    # 全部校验通过，执行入住
    from datetime import datetime
    check_in_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    db.execute(
        'INSERT INTO accommodations (student_id, room_id, bed_no, check_in_date, status, remark) VALUES (?, ?, ?, ?, ?, ?)',
        (student_id, room_id, bed_no, check_in_date, 'active', remark or None)
    )

    # 更新房间入住人数
    new_occupancy = room['current_occupancy'] + 1
    new_status = 'full' if new_occupancy >= room['capacity'] else 'available'
    db.execute(
        'UPDATE dorm_rooms SET current_occupancy=?, status=? WHERE id=?',
        (new_occupancy, new_status, room_id)
    )

    db.commit()
    flash('入住办理成功', 'success')
    return redirect(url_for('accommodations'))


@app.route('/accommodations/check_out/<int:id>', methods=['POST'])
def check_out(id):
    """
    办理退宿（类比图书归还）

    退宿流程：
    1. 将入住记录状态改为 checked_out
    2. 记录退宿时间
    3. 房间入住人数 -1
    4. 如果房间之前是"满员"，改为"有空位"
    """
    db = get_db()

    # 获取入住记录
    record = db.execute(
        'SELECT * FROM accommodations WHERE id=?', (id,)
    ).fetchone()

    if not record or record['status'] != 'active':
        flash('无效的入住记录', 'error')
        return redirect(url_for('accommodations'))

    from datetime import datetime
    check_out_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 第1、2步：更新入住记录状态和退宿时间
    db.execute(
        'UPDATE accommodations SET status=?, check_out_date=? WHERE id=?',
        ('checked_out', check_out_date, id)
    )

    # 获取房间信息
    room = db.execute(
        'SELECT * FROM dorm_rooms WHERE id=?', (record['room_id'],)
    ).fetchone()

    # 第3、4步：更新房间入住人数和状态
    new_occupancy = room['current_occupancy'] - 1
    new_status = 'available'  # 退宿后一定有空位
    db.execute(
        'UPDATE dorm_rooms SET current_occupancy=?, status=? WHERE id=?',
        (new_occupancy, new_status, room['id'])
    )

    db.commit()
    flash('退宿办理成功', 'success')
    return redirect(url_for('accommodations'))


# ============================================================
# API 接口（用于前端动态获取数据）
# ============================================================

@app.route('/api/room_beds/<int:room_id>')
def room_beds(room_id):
    """
    获取指定房间的床位占用情况
    用于入住表单中动态显示哪些床位可选
    """
    db = get_db()

    room = db.execute(
        'SELECT * FROM dorm_rooms WHERE id=?', (room_id,)
    ).fetchone()

    if not room:
        return jsonify({'error': '房间不存在'}), 404

    # 查询该房间所有已占用的床位
    occupied_beds = db.execute(
        "SELECT bed_no FROM accommodations WHERE room_id=? AND status='active'",
        (room_id,)
    ).fetchall()

    occupied_set = {row['bed_no'] for row in occupied_beds}

    # 构造床位列表
    beds = []
    for i in range(1, room['capacity'] + 1):
        beds.append({
            'bed_no': i,
            'occupied': i in occupied_set
        })

    return jsonify({
        'room_number': room['room_number'],
        'capacity': room['capacity'],
        'current_occupancy': room['current_occupancy'],
        'beds': beds
    })


# ============================================================
# 启动服务器
# ============================================================

if __name__ == '__main__':
    # 初始化数据库（每次启动都执行，确保表和数据存在）
    # Render 免费版会定期清除文件，所以每次启动都重新建表和插入数据
    init_db()

    # 从环境变量读取端口号
    # Render 使用 PORT 环境变量，本地开发默认 5000
    port = int(os.environ.get('PORT', os.environ.get('DEPLOY_RUN_PORT', 5000)))

    # debug 参数：本地开发用 True，线上部署用 False
    debug = os.environ.get('FLASK_DEBUG', '1') == '1'

    app.run(host='0.0.0.0', port=port, debug=debug)
