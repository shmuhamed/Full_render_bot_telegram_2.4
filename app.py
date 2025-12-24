import os
import logging
import threading
import time
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_admin import Admin
from flask_admin.contrib.sqla import ModelView
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json
import sys

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Создаем Flask приложение
app = Flask(__name__)

# ВАШИ ДАННЫЕ
app.config['SECRET_KEY'] = 'suvtekin-secret-key-2024-muha-muhamed'
TELEGRAM_TOKEN = '8586126815:AAHAGyah7Oz-8mHzUcFvRcHV3Dsug3sPT4g'
TELEGRAM_ADMIN_ID = '6349730260'

# База данных
database_url = os.getenv('DATABASE_URL')
if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cars.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Импортируем и инициализируем базу данных
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy(app)

# Модели базы данных
class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    telegram_id = db.Column(db.String(50))
    role = db.Column(db.String(20), default='user')
    permissions = db.Column(db.Text, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_permissions(self):
        return json.loads(self.permissions) if self.permissions else {}
    
    def set_permissions(self, perms):
        self.permissions = json.dumps(perms)
    
    def is_authenticated(self):
        return True
    
    def is_active(self):
        return True
    
    def is_anonymous(self):
        return False
    
    def get_id(self):
        return str(self.id)

class Car(db.Model):
    __tablename__ = 'cars'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    price_usd = db.Column(db.Float, nullable=False)
    price_category = db.Column(db.String(50))
    brand = db.Column(db.String(100))
    model = db.Column(db.String(100))
    year = db.Column(db.Integer)
    mileage_km = db.Column(db.Integer)
    fuel_type = db.Column(db.String(50))
    transmission = db.Column(db.String(50))
    color = db.Column(db.String(50))
    engine_capacity = db.Column(db.Float)
    photo_url = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Car {self.title}>'

class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    car_id = db.Column(db.Integer, db.ForeignKey('cars.id'))
    telegram_user_id = db.Column(db.String(50))
    telegram_username = db.Column(db.String(100))
    telegram_first_name = db.Column(db.String(100))
    telegram_last_name = db.Column(db.String(100))
    full_name = db.Column(db.String(200))
    phone = db.Column(db.String(50))
    email = db.Column(db.String(100))
    message = db.Column(db.Text)
    status = db.Column(db.String(20), default='new')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    car = db.relationship('Car', backref='orders')

class PriceCategory(db.Model):
    __tablename__ = 'price_categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    min_price_usd = db.Column(db.Float)
    max_price_usd = db.Column(db.Float)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Инициализация базы данных
def init_database():
    with app.app_context():
        db.create_all()
        
        # Создаем админа
        if not User.query.filter_by(username='muha').first():
            admin_user = User(
                username='muha',
                password=generate_password_hash('muhamed'),
                role='admin'
            )
            db.session.add(admin_user)
            logger.info("✅ Создан пользователь admin: muha")
        
        # Создаем ценовые категории
        categories = [
            ('0-3000$', 0, 3000),
            ('3000-6000$', 3000, 6000),
            ('6000-10000$', 6000, 10000),
            ('10000-20000$', 10000, 20000),
            ('20000+$', 20000, 1000000)
        ]
        
        for name, min_p, max_p in categories:
            if not PriceCategory.query.filter_by(name=name).first():
                category = PriceCategory(
                    name=name,
                    min_price_usd=min_p,
                    max_price_usd=max_p,
                    is_active=True
                )
                db.session.add(category)
        
        # Добавляем примеры автомобилей
        if Car.query.count() == 0:
            sample_cars = [
                {
                    'title': 'Toyota Camry 2020',
                    'description': 'Отличное состояние, полная комплектация',
                    'price_usd': 25000,
                    'price_category': '20000+$',
                    'brand': 'Toyota',
                    'model': 'Camry',
                    'year': 2020,
                    'mileage_km': 45000,
                    'fuel_type': 'Бензин',
                    'transmission': 'Автомат',
                    'color': 'Черный',
                    'engine_capacity': 2.5,
                    'photo_url': 'https://images.unsplash.com/photo-1621007947382-bb3c3994e3fb?ixlib=rb-4.0.3&auto=format&fit=crop&w=800&q=80'
                },
                {
                    'title': 'Honda Civic 2018',
                    'description': 'Экономичный и надежный автомобиль',
                    'price_usd': 18000,
                    'price_category': '10000-20000$',
                    'brand': 'Honda',
                    'model': 'Civic',
                    'year': 2018,
                    'mileage_km': 60000,
                    'fuel_type': 'Бензин',
                    'transmission': 'Механика',
                    'color': 'Белый',
                    'engine_capacity': 1.8,
                    'photo_url': 'https://images.unsplash.com/photo-1593941707882-a5bba5338fe2?ixlib=rb-4.0.3&auto=format&fit=crop&w=800&q=80'
                },
                {
                    'title': 'BMW X5 2019',
                    'description': 'Премиум внедорожник в идеальном состоянии',
                    'price_usd': 45000,
                    'price_category': '20000+$',
                    'brand': 'BMW',
                    'model': 'X5',
                    'year': 2019,
                    'mileage_km': 35000,
                    'fuel_type': 'Дизель',
                    'transmission': 'Автомат',
                    'color': 'Серый',
                    'engine_capacity': 3.0,
                    'photo_url': 'https://images.unsplash.com/photo-1555212697-194d092e3b8f?ixlib=rb-4.0.3&auto=format&fit=crop&w=800&q=80'
                }
            ]
            
            for car_data in sample_cars:
                car = Car(**car_data)
                db.session.add(car)
        
        db.session.commit()
        logger.info("✅ База данных инициализирована")

# Инициализируем базу данных
init_database()

# Настройка Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Кастомная ModelView для админки с загрузкой фото
class CarModelView(ModelView):
    column_list = ['id', 'title', 'price_usd', 'mileage_km', 'brand', 'model', 'year', 'is_active']
    column_searchable_list = ['title', 'brand', 'model']
    column_filters = ['price_category', 'year', 'is_active']
    column_labels = {
        'price_usd': 'Цена ($)',
        'mileage_km': 'Пробег (км)',
        'photo_url': 'URL фото'
    }
    form_columns = ['title', 'description', 'price_usd', 'price_category', 'brand', 'model', 
                   'year', 'mileage_km', 'fuel_type', 'transmission', 'color', 
                   'engine_capacity', 'photo_url', 'is_active']
    
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == 'admin'
    
    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('login'))
    
    def on_model_change(self, form, model, is_created):
        # Автоматически определяем ценовую категорию
        price = model.price_usd
        if price <= 3000:
            model.price_category = '0-3000$'
        elif price <= 6000:
            model.price_category = '3000-6000$'
        elif price <= 10000:
            model.price_category = '6000-10000$'
        elif price <= 20000:
            model.price_category = '10000-20000$'
        else:
            model.price_category = '20000+$'

class OrderModelView(ModelView):
    column_list = ['id', 'car', 'full_name', 'phone', 'status', 'created_at']
    column_filters = ['status']
    column_searchable_list = ['full_name', 'phone']
    form_columns = ['status', 'car']
    
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == 'admin'
    
    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('login'))

class UserModelView(ModelView):
    column_list = ['id', 'username', 'role', 'telegram_id', 'created_at']
    form_columns = ['username', 'password', 'role', 'telegram_id']
    
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == 'admin'
    
    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('login'))
    
    def on_model_change(self, form, model, is_created):
        if form.password.data:
            model.password = generate_password_hash(form.password.data)

class PriceCategoryModelView(ModelView):
    column_list = ['id', 'name', 'min_price_usd', 'max_price_usd', 'is_active']
    column_labels = {
        'min_price_usd': 'Мин цена ($)',
        'max_price_usd': 'Макс цена ($)'
    }
    form_columns = ['name', 'min_price_usd', 'max_price_usd', 'is_active']
    
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == 'admin'
    
    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('login'))

# Создаем админку
admin = Admin(app, name='Suvtekin Auto', template_mode='bootstrap3')
admin.add_view(CarModelView(Car, db.session, name='Автомобили'))
admin.add_view(OrderModelView(Order, db.session, name='Заказы'))
admin.add_view(PriceCategoryModelView(PriceCategory, db.session, name='Категории цен'))
admin.add_view(UserModelView(User, db.session, name='Пользователи'))

# Роуты
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin.index'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash('Успешный вход!', 'success')
            return redirect(url_for('admin.index'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Вход - Suvtekin Auto</title>
        <style>
            body { font-family: Arial; background: #f5f5f5; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
            .login-container { background: white; padding: 40px; border-radius: 10px; box-shadow: 0 5px 20px rgba(0,0,0,0.1); width: 100%; max-width: 400px; }
            h2 { color: #333; text-align: center; margin-bottom: 10px; }
            p { color: #666; text-align: center; margin-bottom: 30px; }
            .form-group { margin-bottom: 20px; }
            label { display: block; margin-bottom: 5px; color: #555; }
            input { width: 100%; padding: 12px; border: 1px solid #ddd; border-radius: 5px; box-sizing: border-box; }
            button { background: #007bff; color: white; border: none; padding: 12px 20px; border-radius: 5px; width: 100%; cursor: pointer; font-size: 16px; }
            button:hover { background: #0056b3; }
            .alert { padding: 10px; border-radius: 5px; margin-bottom: 20px; }
            .alert-success { background: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
            .alert-danger { background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
            .demo-creds { background: #e9ecef; padding: 10px; border-radius: 5px; margin-top: 20px; font-size: 14px; }
        </style>
    </head>
    <body>
        <div class="login-container">
            <h2>🚗 Suvtekin Auto</h2>
            <p>Панель управления автосалоном</p>
            
            <form method="POST">
                <div class="form-group">
                    <label for="username">Логин</label>
                    <input type="text" id="username" name="username" value="muha" required>
                </div>
                
                <div class="form-group">
                    <label for="password">Пароль</label>
                    <input type="password" id="password" name="password" value="muhamed" required>
                </div>
                
                <button type="submit">Войти в систему</button>
            </form>
            
            <div class="demo-creds">
                <strong>Тестовые данные:</strong><br>
                Логин: <strong>muha</strong><br>
                Пароль: <strong>muhamed</strong>
            </div>
        </div>
    </body>
    </html>
    '''

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'success')
    return redirect(url_for('login'))

@app.route('/health')
def health_check():
    return jsonify({
        'status': 'ok',
        'service': 'Suvtekin Auto',
        'timestamp': datetime.utcnow().isoformat()
    })

@app.route('/test-bot')
def test_bot():
    """Тестовая страница для проверки бота"""
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Тест бота - Suvtekin Auto</title>
        <style>
            body { font-family: Arial; padding: 20px; }
            .container { max-width: 600px; margin: 0 auto; }
            .status { padding: 10px; border-radius: 5px; margin: 10px 0; }
            .success { background: #d4edda; color: #155724; }
            .error { background: #f8d7da; color: #721c24; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🤖 Тест Telegram бота</h1>
            <p>1. Откройте Telegram</p>
            <p>2. Найдите бота: <strong>@suvtekinn_bot</strong></p>
            <p>3. Напишите: <code>/start</code></p>
            <p>4. Если бот ответит - всё работает!</p>
            <div class="status success" id="status">Статус: проверка...</div>
        </div>
    </body>
    </html>
    '''

# ПРОСТОЙ TELEGRAM БОТ БЕЗ СЛОЖНЫХ ЗАВИСИМОСТЕЙ
def telegram_bot_simple():
    """Упрощенный Telegram бот"""
    try:
        # Используем requests вместо python-telegram-bot
        import requests
        import json as json_lib
        
        logger.info("🤖 Запуск упрощенного Telegram бота...")
        
        # Базовый URL API Telegram
        BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
        
        # Получаем последние обновления
        def get_updates(offset=None):
            url = f"{BASE_URL}/getUpdates"
            params = {'timeout': 30, 'offset': offset}
            response = requests.get(url, params=params)
            return response.json()
        
        # Отправляем сообщение
        def send_message(chat_id, text):
            url = f"{BASE_URL}/sendMessage"
            params = {'chat_id': chat_id, 'text': text}
            response = requests.post(url, params=params)
            return response.json()
        
        # Отправляем фото с описанием
        def send_photo(chat_id, photo_url, caption):
            url = f"{BASE_URL}/sendPhoto"
            params = {'chat_id': chat_id, 'photo': photo_url, 'caption': caption}
            response = requests.post(url, params=params)
            return response.json()
        
        # Команды бота
        def handle_command(chat_id, command, username, first_name):
            if command == '/start':
                message = f"🚗 Привет, {first_name}!\n\nДобро пожаловать в Suvtekin Auto!\n\n"
                message += "Доступные команды:\n"
                message += "/start - Начало работы\n"
                message += "/help - Помощь\n"
                message += "/cars - Показать автомобили\n"
                message += "/categories - Ценовые категории\n\n"
                message += "Цены в долларах ($)\n"
                message += "Пробег в километрах (км)"
                send_message(chat_id, message)
            
            elif command == '/help':
                message = "📋 Помощь по боту:\n\n"
                message += "1. /cars - Посмотреть автомобили\n"
                message += "2. /categories - Ценовые категории\n"
                message += "3. Для заказа нажмите 'Заказать' под авто"
                send_message(chat_id, message)
            
            elif command == '/cars':
                with app.app_context():
                    cars = Car.query.filter_by(is_active=True).limit(3).all()
                    
                    if not cars:
                        send_message(chat_id, "🚗 Автомобили не найдены")
                        return
                    
                    for car in cars:
                        caption = (
                            f"🚗 {car.title}\n\n"
                            f"💰 Цена: ${car.price_usd:,.0f}\n"
                            f"📏 Пробег: {car.mileage_km:,} км\n"
                            f"🏭 Марка: {car.brand}\n"
                            f"📅 Год: {car.year}\n"
                            f"⛽ Топливо: {car.fuel_type}\n"
                            f"⚙️ КПП: {car.transmission}\n\n"
                            f"{car.description}"
                        )
                        
                        if car.photo_url:
                            try:
                                send_photo(chat_id, car.photo_url, caption)
                            except:
                                send_message(chat_id, caption)
                        else:
                            send_message(chat_id, caption)
            
            elif command == '/categories':
                with app.app_context():
                    categories = PriceCategory.query.filter_by(is_active=True).all()
                    
                    message = "💰 Ценовые категории:\n\n"
                    for cat in categories:
                        count = Car.query.filter(
                            Car.price_usd >= cat.min_price_usd,
                            Car.price_usd <= cat.max_price_usd,
                            Car.is_active == True
                        ).count()
                        message += f"{cat.name}: {count} авто\n"
                    
                    send_message(chat_id, message)
        
        # Уведомление админу о новом заказе
        def notify_admin(order_data):
            try:
                message = f"📥 НОВЫЙ ЗАКАЗ!\n\n"
                message += f"Автомобиль: {order_data['car_title']}\n"
                message += f"Цена: ${order_data['price']:,.0f}\n"
                message += f"Клиент: {order_data['full_name']}\n"
                message += f"Телефон: {order_data['phone']}\n"
                message += f"Telegram: @{order_data['username']}"
                
                send_message(TELEGRAM_ADMIN_ID, message)
                logger.info(f"✅ Отправлено уведомление админу")
            except Exception as e:
                logger.error(f"❌ Ошибка уведомления: {e}")
        
        logger.info("✅ Telegram бот запущен")
        
        # Основной цикл бота
        offset = 0
        while True:
            try:
                updates = get_updates(offset)
                
                if updates.get('ok'):
                    for update in updates.get('result', []):
                        offset = update['update_id'] + 1
                        
                        # Обработка сообщений
                        if 'message' in update:
                            message = update['message']
                            chat_id = message['chat']['id']
                            username = message['chat'].get('username', '')
                            first_name = message['chat'].get('first_name', '')
                            
                            if 'text' in message:
                                text = message['text']
                                handle_command(chat_id, text, username, first_name)
                
                time.sleep(1)
                
            except Exception as e:
                logger.error(f"❌ Ошибка в цикле бота: {e}")
                time.sleep(5)
    
    except Exception as e:
        logger.error(f"❌ Критическая ошибка Telegram бота: {e}")
        time.sleep(30)
        telegram_bot_simple()

# Запуск бота в отдельном потоке
def start_bot():
    """Запуск упрощенного бота"""
    try:
        bot_thread = threading.Thread(target=telegram_bot_simple, daemon=True)
        bot_thread.start()
        logger.info("🤖 Telegram бот запущен в фоне")
    except Exception as e:
        logger.error(f"❌ Не удалось запустить бот: {e}")

# Запускаем бота
start_bot()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    logger.info(f"🚀 Запуск Suvtekin Auto на порту {port}")
    logger.info(f"🌐 Сайт: http://localhost:{port}")
    logger.info(f"🔗 Админка: http://localhost:{port}/admin")
    logger.info(f"🔑 Логин: muha, Пароль: muhamed")
    logger.info(f"🤖 Telegram бот: @suvtekinn_bot")
    app.run(host='0.0.0.0', port=port, debug=False)
