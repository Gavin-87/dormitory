"""
数据库模块 - db.py

功能：创建数据库表、初始化测试数据、提供数据库连接

说明：
  - 当前使用 SQLite（Python 自带，无需安装）
  - 如需切换 MySQL，只需修改 get_db() 函数中的连接代码
  - 建表语句已按 MySQL 兼容语法编写，切换时只需改两处：
      1. AUTOINCREMENT → AUTO_INCREMENT
      2. datetime('now') → NOW()
"""

import sqlite3
import os

# 数据库文件路径（SQLite 就是一个本地文件）
DB_PATH = os.path.join(os.path.dirname(__file__), 'dormitory.db')


def get_db():
    """
    获取数据库连接

    【当前】SQLite 版本：
      conn = sqlite3.connect(DB_PATH)

    【切换 MySQL】只需改成：
      import pymysql
      conn = pymysql.connect(
          host='localhost',
          user='root',
          password='你的密码',
          database='dormitory',
          charset='utf8mb4',
          cursorclass=pymysql.cursors.DictCursor
      )
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 让查询结果可以用列名访问
    conn.execute("PRAGMA foreign_keys = ON")  # 开启外键约束
    return conn


def init_db():
    """
    初始化数据库：创建表 + 插入测试数据
    
    说明：
      - 本地开发：只在数据库文件不存在时创建
      - 线上部署（Render等）：每次启动都重建，因为免费版会定期清除文件
    """
    # 如果表已存在则跳过（避免重复创建）
    conn = get_db()
    cursor = conn.cursor()

    # 检查 buildings 表是否已存在
    table_exists = cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='buildings'"
    ).fetchone()

    if table_exists:
        conn.close()
        return

    # ========== 建表语句 ==========
    # 注释中标注了对应的 MySQL 语法差异

    # 楼栋表
    # MySQL: id INT PRIMARY KEY AUTO_INCREMENT
    cursor.execute('''
        CREATE TABLE buildings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(50) NOT NULL,          -- 楼栋名称
            floors INT NOT NULL,                -- 楼层数
            gender_type VARCHAR(10) NOT NULL,    -- 性别类型: male/female/mixed
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 宿舍房间表
    # building_id 是外键，关联 buildings 表
    cursor.execute('''
        CREATE TABLE dorm_rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            building_id INT NOT NULL,           -- 所属楼栋ID
            room_number VARCHAR(20) NOT NULL,   -- 房间号
            floor INT NOT NULL,                 -- 所在楼层
            capacity INT NOT NULL DEFAULT 4,    -- 床位容量
            current_occupancy INT NOT NULL DEFAULT 0,  -- 当前入住人数
            status VARCHAR(20) NOT NULL DEFAULT 'available',  -- 状态: available/full/maintenance
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        )
    ''')

    # 学生表
    cursor.execute('''
        CREATE TABLE students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_no VARCHAR(20) NOT NULL UNIQUE,  -- 学号，唯一
            name VARCHAR(50) NOT NULL,               -- 姓名
            gender VARCHAR(10) NOT NULL,              -- 性别: male/female
            department VARCHAR(100),                  -- 院系
            class_name VARCHAR(100),                  -- 班级
            phone VARCHAR(20),                        -- 电话
            email VARCHAR(100),                       -- 邮箱
            status VARCHAR(20) NOT NULL DEFAULT 'active',  -- 状态: active/graduated/inactive
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 入住记录表（类比图书借阅记录）
    cursor.execute('''
        CREATE TABLE accommodations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INT NOT NULL,           -- 学生ID
            room_id INT NOT NULL,              -- 房间ID
            bed_no INT NOT NULL,               -- 床位号
            check_in_date TIMESTAMP NOT NULL,   -- 入住时间
            check_out_date TIMESTAMP,           -- 退宿时间
            status VARCHAR(20) NOT NULL DEFAULT 'active',  -- 状态: active/checked_out
            remark TEXT,                        -- 备注
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id),
            FOREIGN KEY (room_id) REFERENCES dorm_rooms(id)
        )
    ''')

    # ========== 插入测试数据 ==========

    # 5 栋楼
    cursor.executemany(
        'INSERT INTO buildings (name, floors, gender_type) VALUES (?, ?, ?)',
        [
            ('1号楼', 6, 'male'),
            ('2号楼', 6, 'male'),
            ('3号楼', 6, 'female'),
            ('4号楼', 6, 'female'),
            ('5号楼', 4, 'mixed'),
        ]
    )

    # 20 间房
    cursor.executemany(
        'INSERT INTO dorm_rooms (building_id, room_number, floor, capacity, current_occupancy, status) VALUES (?, ?, ?, ?, ?, ?)',
        [
            # 1号楼 (男生)
            (1, '101', 1, 4, 3, 'available'),
            (1, '102', 1, 4, 4, 'full'),
            (1, '201', 2, 4, 2, 'available'),
            (1, '202', 2, 4, 4, 'full'),
            (1, '301', 3, 4, 1, 'available'),
            (1, '302', 3, 4, 0, 'available'),
            (1, '401', 4, 4, 4, 'full'),
            (1, '402', 4, 4, 0, 'maintenance'),
            # 2号楼 (男生)
            (2, '101', 1, 4, 4, 'full'),
            (2, '102', 1, 4, 3, 'available'),
            (2, '201', 2, 4, 2, 'available'),
            (2, '202', 2, 4, 4, 'full'),
            # 3号楼 (女生)
            (3, '101', 1, 4, 4, 'full'),
            (3, '102', 1, 4, 3, 'available'),
            (3, '201', 2, 4, 2, 'available'),
            (3, '202', 2, 4, 1, 'available'),
            # 4号楼 (女生)
            (4, '101', 1, 4, 4, 'full'),
            (4, '201', 2, 4, 0, 'available'),
            # 5号楼 (混合)
            (5, '101', 1, 2, 2, 'full'),
            (5, '201', 2, 2, 1, 'available'),
        ]
    )

    # 20 名学生
    cursor.executemany(
        'INSERT INTO students (student_no, name, gender, department, class_name, phone, email, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        [
            ('2024001', '张明', 'male', '计算机学院', '计算机2401班', '13800138001', 'zhangming@edu.cn', 'active'),
            ('2024002', '李强', 'male', '计算机学院', '计算机2401班', '13800138002', 'liqiang@edu.cn', 'active'),
            ('2024003', '王伟', 'male', '电子信息学院', '电信2401班', '13800138003', 'wangwei@edu.cn', 'active'),
            ('2024004', '刘洋', 'male', '电子信息学院', '电信2402班', '13800138004', 'liuyang@edu.cn', 'active'),
            ('2024005', '陈杰', 'male', '机械工程学院', '机械2401班', '13800138005', 'chenjie@edu.cn', 'active'),
            ('2024006', '赵磊', 'male', '机械工程学院', '机械2401班', '13800138006', 'zhaolei@edu.cn', 'active'),
            ('2024007', '周涛', 'male', '数学学院', '数学2401班', '13800138007', 'zhoutao@edu.cn', 'active'),
            ('2024008', '吴鹏', 'male', '物理学院', '物理2401班', '13800138008', 'wupeng@edu.cn', 'active'),
            ('2024009', '孙浩', 'male', '计算机学院', '计算机2402班', '13800138009', 'sunhao@edu.cn', 'active'),
            ('2024010', '郑凯', 'male', '计算机学院', '计算机2402班', '13800138010', 'zhengkai@edu.cn', 'active'),
            ('2024011', '李雪', 'female', '外国语学院', '英语2401班', '13800138011', 'lixue@edu.cn', 'active'),
            ('2024012', '王芳', 'female', '外国语学院', '英语2401班', '13800138012', 'wangfang@edu.cn', 'active'),
            ('2024013', '张丽', 'female', '经济管理学院', '经管2401班', '13800138013', 'zhangli@edu.cn', 'active'),
            ('2024014', '刘婷', 'female', '经济管理学院', '经管2401班', '13800138014', 'liuting@edu.cn', 'active'),
            ('2024015', '陈静', 'female', '艺术设计学院', '设计2401班', '13800138015', 'chenjing@edu.cn', 'active'),
            ('2024016', '赵敏', 'female', '艺术设计学院', '设计2401班', '13800138016', 'zhaomin@edu.cn', 'active'),
            ('2024017', '周琳', 'female', '计算机学院', '计算机2403班', '13800138017', 'zhoulin@edu.cn', 'active'),
            ('2024018', '吴颖', 'female', '数学学院', '数学2402班', '13800138018', 'wuying@edu.cn', 'active'),
            ('2024019', '黄鑫', 'male', '计算机学院', '计算机2401班', '13800138019', 'huangxin@edu.cn', 'active'),
            ('2024020', '林峰', 'male', '电子信息学院', '电信2401班', '13800138020', 'linfeng@edu.cn', 'active'),
        ]
    )

    # 20 条入住记录
    cursor.executemany(
        'INSERT INTO accommodations (student_id, room_id, bed_no, check_in_date, status, remark) VALUES (?, ?, ?, ?, ?, ?)',
        [
            # 1号楼101 (3人)
            (1, 1, 1, '2024-09-01 08:00:00', 'active', None),
            (2, 1, 2, '2024-09-01 08:30:00', 'active', None),
            (3, 1, 3, '2024-09-01 09:00:00', 'active', None),
            # 1号楼102 (4人满)
            (4, 2, 1, '2024-09-01 08:00:00', 'active', None),
            (5, 2, 2, '2024-09-01 08:30:00', 'active', None),
            (6, 2, 3, '2024-09-01 09:00:00', 'active', None),
            (19, 2, 4, '2024-09-01 09:30:00', 'active', None),
            # 1号楼201 (2人)
            (7, 3, 1, '2024-09-01 08:00:00', 'active', None),
            (8, 3, 2, '2024-09-01 08:30:00', 'active', None),
            # 1号楼202 (4人满)
            (9, 4, 1, '2024-09-01 08:00:00', 'active', None),
            (10, 4, 2, '2024-09-01 08:30:00', 'active', None),
            (20, 4, 3, '2024-09-01 09:00:00', 'active', None),
            (5, 4, 4, '2024-09-02 10:00:00', 'checked_out', '转至1号楼102'),
            # 3号楼101 (4人满)
            (11, 13, 1, '2024-09-01 08:00:00', 'active', None),
            (12, 13, 2, '2024-09-01 08:30:00', 'active', None),
            (13, 13, 3, '2024-09-01 09:00:00', 'active', None),
            (14, 13, 4, '2024-09-01 09:30:00', 'active', None),
            # 3号楼102 (3人)
            (15, 14, 1, '2024-09-01 08:00:00', 'active', None),
            (16, 14, 2, '2024-09-01 08:30:00', 'active', None),
            (17, 14, 3, '2024-09-01 09:00:00', 'active', None),
        ]
    )

    conn.commit()
    conn.close()
    print("数据库初始化完成！")


if __name__ == '__main__':
    init_db()
