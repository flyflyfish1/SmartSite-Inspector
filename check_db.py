import pymysql

print("=== 正在连接 MySQL (root / 123456) ===")
try:
    conn = pymysql.connect(
        host='localhost', user='root', password='123456',
        cursorclass=pymysql.cursors.DictCursor
    )
    print("✅ 连接成功！")
    with conn.cursor() as cur:
        cur.execute('SHOW DATABASES')
        dbs = cur.fetchall()
        print("\n=== 所有数据库 ===")
        for d in dbs:
            print("  -", list(d.values())[0])
    conn.close()

    print("\n=== 尝试连接 workshop_safety_db ===")
    try:
        conn2 = pymysql.connect(
            host='localhost', user='root', password='123456',
            database='workshop_safety_db',
            cursorclass=pymysql.cursors.DictCursor
        )
        with conn2.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = cur.fetchall()
            print("=== 数据表 ===")
            for t in tables:
                print("  -", list(t.values())[0])

            cur.execute('SELECT COUNT(*) as cnt FROM alerts')
            cnt = cur.fetchone()
            print(f"\nalerts 表共有 {cnt['cnt']} 条记录")

            if cnt['cnt'] > 0:
                cur.execute('SELECT id, timestamp, description FROM alerts ORDER BY id DESC LIMIT 5')
                rows = cur.fetchall()
                print("\n=== 最新 5 条记录 ===")
                for r in rows:
                    print(f"  [{r['id']}] {r['timestamp']} | {r['description']}")
        conn2.close()
    except Exception as e2:
        print(f"workshop_safety_db 不存在或无法访问: {e2}")

except Exception as e:
    print(f"❌ 连接失败: {e}")
    print("\n可能的原因:")
    print("  1. MySQL 服务未启动")
    print("  2. 密码不是 123456")
    print("  3. root 用户未开放本地连接权限")
