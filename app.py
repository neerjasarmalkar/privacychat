

from flask import Flask, render_template, request, redirect, session
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'

# For Vercel, we need to ensure Socket.IO handles the app correctly
# and falls back to polling since WebSockets are not supported.
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# In-memory user storage (for demo)
users = {}  # username -> sid
user_ids = {}  # username -> unique_id
user_status = {}  # username -> {online: bool, last_seen: timestamp}
offline_messages = {}  # username -> list of messages/files
chat_history = []  # list of all messages securely stored
next_user_id = 1

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        session['username'] = username
        return redirect('/chat')
    return render_template('login.html')

@app.route('/chat')
def chat():
    if 'username' not in session:
        return redirect('/')
    return render_template('chat.html', username=session['username'])

def broadcast_user_status(username):
    status = user_status.get(username, {'online': False, 'last_seen': None})
    emit('user_status', {
        'username': username,
        'online': status['online'],
        'last_seen': status['last_seen']
    }, broadcast=True)


@socketio.on('connect')
def connect():
    global next_user_id
    username = session.get('username')
    if username:
        users[username] = request.sid
        user_ids[username] = next_user_id
        user_id = next_user_id
        print(f'User {username} (ID: {next_user_id}) connected')
        next_user_id += 1

        user_status[username] = {'online': True, 'last_seen': None}
        broadcast_user_status(username)

        # Send user ID to client
        emit('user_id', {'id': user_id})

        # Send current status list to the connecting client
        for u, status in user_status.items():
            emit('user_status', {
                'username': u,
                'online': status['online'],
                'last_seen': status['last_seen']
            })

        # Send offline messages
        if username in offline_messages:
            for msg in offline_messages[username]:
                if msg['type'] == 'text':
                    emit('receive_message', msg)
                elif msg['type'] == 'file':
                    emit('receive_file', msg)
            del offline_messages[username]

        # Send full chat history
        user_history = [msg for msg in chat_history if msg['sender'] == username or msg.get('receiver') == username]
        emit('chat_history', user_history)

@socketio.on('private_message')
def handle_private(data):
    sender = session.get('username')
    receiver = data['to']
    message = data['message']

    sender_id = user_ids.get(sender)
    msg_data = {
        'sender': sender,
        'sender_id': sender_id,
        'message': message,
        'type': 'text',
        'receiver': receiver,
        'time': data.get('time', __import__('datetime').datetime.now().isoformat())
    }

    chat_history.append(msg_data)

    if receiver in users:
        emit('receive_message', msg_data, to=users[receiver])
    else:
        if receiver not in offline_messages:
            offline_messages[receiver] = []
        offline_messages[receiver].append(msg_data)


@socketio.on('file_upload')
def handle_file_upload(data):
    sender = session.get('username')
    receiver = data['to']
    filename = data.get('filename')
    filedata = data.get('data')

    sender_id = user_ids.get(sender)
    msg_data = {
        'sender': sender,
        'sender_id': sender_id,
        'filename': filename,
        'data': filedata,
        'type': 'file',
        'receiver': receiver,
        'time': data.get('time', __import__('datetime').datetime.now().isoformat())
    }

    chat_history.append(msg_data)

    if receiver in users:
        emit('receive_file', msg_data, to=users[receiver])
    else:
        if receiver not in offline_messages:
            offline_messages[receiver] = []
        offline_messages[receiver].append(msg_data)

@socketio.on('disconnect')
def disconnect():
    username = session.get('username')
    if username in users:
        user_id = user_ids.get(username)
        del users[username]
        del user_ids[username]
        user_status[username] = {
            'online': False,
            'last_seen': __import__('time').time()
        }
        broadcast_user_status(username)
        print(f'User {username} (ID: {user_id}) disconnected')


if __name__ == '__main__':
    socketio.run(app, host='127.0.0.1', port=5000, debug=True)


