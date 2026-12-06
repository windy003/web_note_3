from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify
from datetime import datetime, timedelta
import sqlite3
import os
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Length, EqualTo, ValidationError
import pytz
from markupsafe import Markup
import dotenv

dotenv.load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')  # 使用安全的随机字符串
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///notes.db'
app.config['REMEMBER_COOKIE_DURATION'] = timedelta(days=30)  # 保持登录30天
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


# 修改时间过滤器，确保正确处理时区
@app.template_filter('format_datetime')
def format_datetime(dt):
    if not dt:
        return ""
    # 确保时间是北京时区
    beijing_tz = pytz.timezone('Asia/Shanghai')
    # 如果时间没有时区信息，假设它是UTC时间，然后转换到北京时间
    if dt.tzinfo is None:
        # 先将其视为UTC时间
        dt = dt.replace(tzinfo=pytz.UTC)
        # 然后转换到北京时间
        dt = dt.astimezone(beijing_tz)
    elif dt.tzinfo != beijing_tz:
        # 如果有时区但不是北京时区，转换到北京时区
        dt = dt.astimezone(beijing_tz)
    # 格式化为易读的时间格式
    return dt.strftime('%Y-%m-%d %H:%M:%S')

# 回收站保留天数：删除后超过该天数会被彻底清除
TRASH_RETENTION_DAYS = 30


class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=True)
    content = db.Column(db.Text, nullable=True)
    # 使用UTC时间存储，显示时再转换
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # 删除时间。为空表示笔记正常；有值表示已移入回收站
    deleted_at = db.Column(db.DateTime, nullable=True)

    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    @property
    def days_left(self):
        """回收站中的笔记距离彻底删除还剩多少天（向上取整）。"""
        if self.deleted_at is None:
            return None
        expire_at = self.deleted_at + timedelta(days=TRASH_RETENTION_DAYS)
        remaining = expire_at - datetime.utcnow()
        days = remaining.days + (1 if remaining.seconds > 0 else 0)
        return max(0, days)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    notes = db.relationship('Note', backref='author', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=4, max=20)])
    password = PasswordField('密码', validators=[DataRequired()])
    submit = SubmitField('登录')

class RegisterForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=4, max=20)])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('确认密码', validators=[
        DataRequired(),
        EqualTo('password', message='两次输入的密码不匹配')
    ])
    submit = SubmitField('注册')

    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError('用户名已被使用')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def purge_expired_trash():
    """彻底删除回收站中超过保留天数的笔记。"""
    cutoff = datetime.utcnow() - timedelta(days=TRASH_RETENTION_DAYS)
    expired = Note.query.filter(
        Note.deleted_at.isnot(None),
        Note.deleted_at < cutoff
    ).all()
    if expired:
        for note in expired:
            db.session.delete(note)
        db.session.commit()

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user, remember=request.form.get('remember') == 'on')
            return redirect(url_for('index'))
        flash('用户名或密码错误')
    return render_template('login.html', form=form)

@app.route('/logout', methods=['GET', 'POST'])
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(username=form.username.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('注册成功，请登录')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/')
@login_required
def index():
    purge_expired_trash()
    notes = Note.query.filter_by(user_id=current_user.id, deleted_at=None).order_by(Note.updated_at.desc()).all()
    return render_template('index.html', notes=notes)

@app.route('/note/<int:note_id>')
@login_required
def view_note(note_id):
    print(f"正在查看笔记 ID: {note_id}")
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash('您没有权限查看这个笔记')
        return redirect(url_for('index'))
    if note.deleted_at is not None:
        flash('该笔记在回收站中')
        return redirect(url_for('trash'))
    # 直接重定向到编辑页面
    return redirect(url_for('edit_note', note_id=note_id))

@app.route('/note/<int:note_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_note(note_id):
    note = Note.query.get_or_404(note_id)
    
    if note.user_id != current_user.id:
        flash('您没有权限编辑此笔记', 'danger')
        return redirect(url_for('index'))

    if note.deleted_at is not None:
        flash('该笔记在回收站中，请先还原后再编辑', 'danger')
        return redirect(url_for('trash'))

    if request.method == 'POST':
        note.title = request.form.get('title')
        note.content = request.form.get('content')
        # 使用UTC时间
        note.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': True, 'message': '笔记已保存'})
        
        flash('笔记已更新', 'success')
        return redirect(url_for('view_note', note_id=note.id))
    
    # 检查当前笔记内容是否为空
    is_content_empty = not note.content or note.content.strip() == ''
    
    return render_template('edit.html', note=note, is_content_empty=is_content_empty)

@app.route('/note/<int:note_id>/delete', methods=['POST'])
@login_required
def delete_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash('您没有权限删除这个笔记')
        return redirect(url_for('index'))
    # 软删除：移入回收站，保留 TRASH_RETENTION_DAYS 天后彻底删除
    note.deleted_at = datetime.utcnow()
    db.session.commit()
    flash(f'笔记已移入回收站，{TRASH_RETENTION_DAYS} 天后将自动彻底删除')
    return redirect(url_for('index'))


@app.route('/trash')
@login_required
def trash():
    """回收站：显示已删除但尚未到期的笔记。"""
    purge_expired_trash()
    notes = Note.query.filter(
        Note.user_id == current_user.id,
        Note.deleted_at.isnot(None)
    ).order_by(Note.deleted_at.desc()).all()
    return render_template('trash.html', notes=notes,
                           retention_days=TRASH_RETENTION_DAYS)


@app.route('/note/<int:note_id>/restore', methods=['POST'])
@login_required
def restore_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash('您没有权限还原这个笔记')
        return redirect(url_for('index'))
    note.deleted_at = None
    db.session.commit()
    flash('笔记已还原')
    return redirect(url_for('trash'))


@app.route('/note/<int:note_id>/delete_permanent', methods=['POST'])
@login_required
def delete_note_permanent(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash('您没有权限删除这个笔记')
        return redirect(url_for('index'))
    db.session.delete(note)
    db.session.commit()
    flash('笔记已彻底删除')
    return redirect(url_for('trash'))


@app.route('/api/note/<int:note_id>/content')
@login_required
def get_note_content(note_id):
    """获取笔记的完整内容"""
    note = Note.query.filter_by(id=note_id, user_id=current_user.id, deleted_at=None).first()

    if not note:
        return jsonify({'error': '笔记不存在或无权限访问'}), 404
    
    return jsonify({
        'id': note.id,
        'title': note.title,
        'content': note.content or ''
    })

@app.route('/api/public/todo')
def public_todo_note():
    """公开只读接口：返回标题为“待做”的笔记。

    供手表等无需登录的只读客户端使用。只按标题精确匹配一条笔记，
    不会暴露其他笔记；接口只支持 GET，没有写入能力。
    """
    title = os.getenv('WATCH_NOTE_TITLE', '待做')
    note = Note.query.filter(
        Note.title == title,
        Note.deleted_at.is_(None)
    ).order_by(Note.updated_at.desc()).first()

    if not note:
        resp = jsonify({'error': '笔记不存在', 'title': title})
        resp.status_code = 404
        resp.headers['Cache-Control'] = 'no-store'
        return resp

    # 与网页端一致，把 UTC 转成北京时间显示
    beijing_tz = pytz.timezone('Asia/Shanghai')
    updated = note.updated_at
    if updated is not None:
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=pytz.UTC).astimezone(beijing_tz)
        else:
            updated = updated.astimezone(beijing_tz)

    resp = jsonify({
        'id': note.id,
        'title': note.title,
        'content': note.content or '',
        'updated_at': updated.strftime('%Y-%m-%d %H:%M:%S') if updated else '',
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/search')
@login_required
def search():
    query = request.args.get('q', '', type=str).strip()
    results = []
    if query:
        like_pattern = f"%{query}%"
        results = Note.query.filter(
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            db.or_(
                Note.title.ilike(like_pattern),
                Note.content.ilike(like_pattern)
            )
        ).order_by(Note.updated_at.desc()).all()

    # 为每个结果生成所有匹配位置的上下文摘要
    match_data = {}
    if query:
        q_lower = query.lower()
        for note in results:
            content = note.content or ''
            content_lower = content.lower()
            # 找到所有匹配位置
            positions = []
            start_search = 0
            while True:
                idx = content_lower.find(q_lower, start_search)
                if idx == -1:
                    break
                positions.append(idx)
                start_search = idx + 1
            # 同时统计标题中的匹配数
            title = note.title or ''
            title_lower = title.lower()
            title_count = 0
            start_search = 0
            while True:
                idx = title_lower.find(q_lower, start_search)
                if idx == -1:
                    break
                title_count += 1
                start_search = idx + 1
            # 生成每个匹配位置的上下文片段
            snippets_list = []
            for idx in positions:
                ctx_start = max(0, idx - 40)
                ctx_end = min(len(content), idx + len(query) + 80)
                prefix = '...' if ctx_start > 0 else ''
                suffix = '...' if ctx_end < len(content) else ''
                snippets_list.append(prefix + content[ctx_start:ctx_end] + suffix)
            match_data[note.id] = {
                'content_count': len(positions),
                'title_count': title_count,
                'total_count': len(positions) + title_count,
                'snippets': snippets_list,
            }

    return render_template('search.html', query=query, results=results, match_data=match_data)


@app.route('/api/search')
@login_required
def api_search():
    query = request.args.get('q', '', type=str).strip()
    if not query:
        return jsonify({'results': []})

    like_pattern = f"%{query}%"
    notes = Note.query.filter(
        Note.user_id == current_user.id,
        Note.deleted_at.is_(None),
        db.or_(
            Note.title.ilike(like_pattern),
            Note.content.ilike(like_pattern)
        )
    ).order_by(Note.updated_at.desc()).all()

    q_lower = query.lower()
    results = []
    for note in notes:
        content = note.content or ''
        content_lower = content.lower()
        title = note.title or ''
        title_lower = title.lower()

        # 统计内容中的匹配
        positions = []
        start_search = 0
        while True:
            idx = content_lower.find(q_lower, start_search)
            if idx == -1:
                break
            positions.append(idx)
            start_search = idx + 1

        # 统计标题中的匹配
        title_count = 0
        start_search = 0
        while True:
            idx = title_lower.find(q_lower, start_search)
            if idx == -1:
                break
            title_count += 1
            start_search = idx + 1

        # 生成上下文片段
        snippets = []
        for idx in positions:
            ctx_start = max(0, idx - 40)
            ctx_end = min(len(content), idx + len(query) + 80)
            prefix = '...' if ctx_start > 0 else ''
            suffix = '...' if ctx_end < len(content) else ''
            snippets.append(prefix + content[ctx_start:ctx_end] + suffix)

        # 格式化时间
        beijing_tz = pytz.timezone('Asia/Shanghai')
        dt = note.updated_at
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=pytz.UTC).astimezone(beijing_tz)
        time_str = dt.strftime('%Y-%m-%d %H:%M:%S') if dt else ''

        results.append({
            'id': note.id,
            'title': title,
            'updated_at': time_str,
            'total_count': len(positions) + title_count,
            'content_count': len(positions),
            'snippets': snippets,
        })

    return jsonify({'results': results})


@app.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        title = request.form['title']
        content = request.form.get('content', '')
        
        if not title:
            flash('标题不能为空')
            return redirect(url_for('create'))
            
        note = Note(
            title=title,
            content=content,
            user_id=current_user.id,
            # 使用UTC时间，显示时再转换
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.session.add(note)
        db.session.commit()
        flash('笔记已创建')
        return redirect(url_for('index'))
    return render_template('create.html')


def init_db():
    """初始化数据库：建表并补齐新增的列（轻量迁移）。"""
    with app.app_context():
        db.create_all()  # 创建表（如果不存在）
        # 为已存在的 note 表补上 deleted_at 列（SQLite 没有自动迁移）
        existing_columns = [row[1] for row in db.session.execute(
            db.text("PRAGMA table_info(note)")
        )]
        if 'deleted_at' not in existing_columns:
            db.session.execute(db.text('ALTER TABLE note ADD COLUMN deleted_at DATETIME'))
        db.session.commit()


# 模块加载时即初始化数据库，确保 gunicorn 等 WSGI 服务器也能正确建表/迁移
init_db()


if __name__ == '__main__':
    # 使用 Cloudflare Tunnel 时，TLS 由 cloudflared 在边缘终止，
    # 本地应用只需以 HTTP 方式监听即可，不需要本地证书
    app.run(host='0.0.0.0', port=5000, debug=False)


