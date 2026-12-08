import json
from typing import Callable
from threading import Thread
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed


class ServerListener(Thread):
    """Контейнер, отвечающий ТОЛЬКО за фоновое чтение сообщений от сервера."""

    def __init__(self, ws_conn, on_message_cb: Callable, on_error_cb: Callable):
        super().__init__()
        self.ws = ws_conn  # Работаем напрямую с сокетом
        self.on_message = on_message_cb
        self.on_error = on_error_cb
        self.daemon = True

    def run(self):
        try:
            while True:
                # Читаем строку из сокета
                raw_msg = self.ws.recv()
                # Десериализуем строку в словарь
                msg = json.loads(raw_msg)
                self.on_message(msg)

        except ConnectionClosed:
            self.on_error("Соединение с сервером потеряно")
        except Exception as e:
            self.on_error(f"[!] Ошибка при получении данных: {e}")


class ChatClient:
    """Главный контейнер клиента, управляющий подключением и отправкой через WebSocket."""
    HOST = '127.0.0.1'
    PORT = 5000

    def __init__(self, on_message_cb: Callable, on_error_cb: Callable):
        self.username = None
        self.ws_url = f"ws://{self.HOST}:{self.PORT}/"
        self.ws_conn = None

        self.on_message = on_message_cb
        self.on_error = on_error_cb
        self.is_connected = False

    def initial_connect(self, on_login_msg_cb: Callable) -> bool:
        """Попытка создать подключение (либо проверка, есть ли оно)"""
        try:
            if not self.is_connected:
                self.ws_conn = connect(self.ws_url)

                # Ждем приветственное сообщение от сервера (запрос имени)
                raw_msg = self.ws_conn.recv()
                msg = json.loads(raw_msg)

                on_login_msg_cb(msg)
                self.is_connected = True
            return True
        except Exception as e:
            self.on_error(f"[-] Не удалось подключиться к серверу: {e}")
            return False

    def send_registration_name(self, username: str, on_login_msg_cb: Callable) -> bool:
        """Отправка имени на сервер для регистрации"""
        try:
            # Сериализуем и отправляем имя
            self.ws_conn.send(json.dumps({"user": username}))

            # Получаем ответ сервера (успешно/занято)
            raw_msg = self.ws_conn.recv()
            msg = json.loads(raw_msg)

            on_login_msg_cb(msg)
            if msg.get("status"):
                self.username = username
                return True
            else:
                return False
        except ConnectionClosed:
            self.on_error("[!] Соединение с сервером потеряно.")
            return False
        except Exception as e:
            self.on_error(f"Ошибка авторизации. Сбой при проверке имени: {e}")
            return False

    def start_listen_chat(self):
        """Запуск слушателя"""
        # Передаем напрямую self.ws_conn
        listener = ServerListener(self.ws_conn, self.on_message, self.on_error)
        listener.start()

    def send_message(self, text: str):
        """Отправка обычного сообщения в чат"""
        if self.ws_conn and text.strip():
            try:
                msg = {"user": self.username, "text": text}
                # Сериализуем перед отправкой
                self.ws_conn.send(json.dumps(msg))
            except ConnectionClosed:
                self.on_error("Не удалось отправить сообщение: соединение разорвано")
            except Exception as e:
                self.on_error(f"Не удалось отправить сообщение: {e}")

    def close(self):
        """Корректное закрытие сокета."""
        if self.ws_conn:
            try:
                self.ws_conn.close()
            except Exception:
                pass
            self.is_connected = False
