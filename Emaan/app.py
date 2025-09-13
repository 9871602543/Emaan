# WhatsApp-like Chat Application - FIXED VERSION
# Requirements: pip install flask supabase python-dotenv

from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_from_directory
from supabase import create_client, Client
import os
from datetime import datetime
import base64
import mimetypes
from werkzeug.utils import secure_filename
import uuid
import traceback
import io

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'  # Change this in production

# Supabase Configuration
SUPABASE_URL = "https://tuqtbhdhgngeucokfvhm.supabase.co"  # Replace with your Supabase URL
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InR1cXRiaGRoZ25nZXVjb2tmdmhtIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTc3NzQ3NDAsImV4cCI6MjA3MzM1MDc0MH0.rF9x7IY4abABmyW2oW_K98VRz6tOkQuL6m_CmMFurOQ"

# Initialize Supabase client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Upload Configuration
UPLOAD_FOLDER = 'chat-files'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp3', 'wav', 'ogg', 'webm', 'mp4', 'mov', 'avi'}
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Create upload directory if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_file_type(filename):
    """Determine if file is image, audio, or video"""
    ext = filename.rsplit('.', 1)[1].lower()
    if ext in {'png', 'jpg', 'jpeg', 'gif'}:
        return 'image'
    elif ext in {'mp3', 'wav', 'ogg', 'webm'}:
        return 'audio'
    elif ext in {'mp4', 'mov', 'avi'}:
        return 'video'
    return 'unknown'

def upload_to_supabase(file_data, filename, content_type):
    """Upload file to Supabase storage and return public URL"""
    try:
        print(f"Uploading to Supabase: {filename}, Type: {content_type}, Size: {len(file_data)} bytes")

        # Generate unique filename
        file_extension = filename.rsplit('.', 1)[1].lower() if '.' in filename else 'bin'
        unique_filename = f"{uuid.uuid4()}.{file_extension}"

        # Ensure bucket exists (this is safe to call multiple times)
        try:
            buckets = supabase.storage.list_buckets()
            bucket_names = [bucket.name for bucket in buckets]

            if 'chat-files' not in bucket_names:
                print("Creating bucket 'chat-files'")
                supabase.storage.create_bucket('chat-files', {
                    'public': True,
                    'file_size_limit': 16777216,  # 16MB
                    'allowed_mime_types': ['image/*', 'audio/*', 'video/*']
                })
        except Exception as bucket_error:
            print(f"Bucket check/creation warning: {bucket_error}")
            # Continue anyway, bucket might already exist

        # Upload file
        upload_response = supabase.storage.from_('chat-files').upload(
            path=unique_filename,
            file=file_data,
            file_options={
                'content-type': content_type,
                'cache-control': '3600',
                'upsert': True  # Allow overwrite if file exists
            }
        )

        print(f"Upload response: {upload_response}")

        # Get public URL
        public_url = supabase.storage.from_('chat-files').get_public_url(unique_filename)

        print(f"Public URL generated: {public_url}")
        return public_url

    except Exception as e:
        print(f"Supabase upload error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        raise e

def get_chat_messages():
    """Helper function to get chat messages between Emaan and Furkan"""
    try:
        # Get messages from Emaan to Furkan
        result1 = supabase.table('messages').select('*').eq('sender', 'Emaan').eq('receiver', 'Furkan').execute()

        # Get messages from Furkan to Emaan  
        result2 = supabase.table('messages').select('*').eq('sender', 'Furkan').eq('receiver', 'Emaan').execute()

        # Combine and sort messages
        messages = []
        if result1.data:
            messages.extend(result1.data)
        if result2.data:
            messages.extend(result2.data)

        # Sort by timestamp
        messages.sort(key=lambda x: x['timestamp'])

        return messages

    except Exception as e:
        print(f"Error fetching messages: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return []

@app.route('/')
def index():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username')
    if username in ['Emaan', 'Furkan']:
        session['username'] = username
        return redirect(url_for('chat'))
    return redirect(url_for('index'))

@app.route('/chat')
def chat():
    if 'username' not in session:
        return redirect(url_for('index'))

    username = session['username']
    other_user = 'Furkan' if username == 'Emaan' else 'Emaan'

    # Get chat history using the helper function
    messages = get_chat_messages()
    print(f"Loaded {len(messages)} messages")

    return render_template('chat.html', 
                         username=username, 
                         other_user=other_user,
                         messages=messages)

@app.route('/send_message', methods=['POST'])
def send_message():
    if 'username' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    sender = session['username']
    receiver = 'Furkan' if sender == 'Emaan' else 'Emaan'

    message_type = 'text'
    content = request.form.get('message', '').strip()
    file_url = None

    print(f"Processing message from {sender} to {receiver}")
    print(f"Content: {content}")
    print(f"Files in request: {list(request.files.keys())}")

    # Handle file upload
    if 'file' in request.files:
        file = request.files['file']
        print(f"File received: {file.filename if file else 'None'}")

        if file and file.filename and allowed_file(file.filename):
            try:
                print(f"Processing file: {file.filename}")

                # Read file data
                file.seek(0)
                file_data = file.read()

                print(f"File size: {len(file_data)} bytes")

                # Determine content type
                content_type = file.content_type
                if not content_type:
                    content_type, _ = mimetypes.guess_type(file.filename)
                    content_type = content_type or 'application/octet-stream'

                print(f"Content type: {content_type}")

                # Upload to Supabase
                try:
                    file_url = upload_to_supabase(file_data, file.filename, content_type)
                    message_type = get_file_type(file.filename)

                    # If no content provided, use filename
                    if not content:
                        content = file.filename

                    print(f"File uploaded successfully: {file_url}")

                except Exception as upload_error:
                    print(f"Supabase upload failed: {upload_error}")

                    # Fallback to local storage
                    print("Falling back to local storage...")
                    filename = secure_filename(file.filename)
                    file_extension = filename.rsplit('.', 1)[1].lower()
                    unique_filename = f"{uuid.uuid4()}.{file_extension}"

                    # Save locally
                    local_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                    with open(local_path, 'wb') as f:
                        f.write(file_data)

                    file_url = f"/uploads/{unique_filename}"
                    message_type = get_file_type(filename)

                    if not content:
                        content = filename

                    print(f"File saved locally: {file_url}")

            except Exception as e:
                print(f"File processing error: {e}")
                print(f"Traceback: {traceback.format_exc()}")
                return jsonify({'error': f'File upload failed: {str(e)}'}), 500
        elif file and file.filename:
            return jsonify({'error': 'File type not allowed'}), 400

    # Validate content
    if not content and not file_url:
        return jsonify({'error': 'Message content or file required'}), 400

    # Save message to database
    try:
        message_data = {
            'sender': sender,
            'receiver': receiver,
            'content': content,
            'message_type': message_type,
            'file_url': file_url,
            'timestamp': datetime.now().isoformat()
        }

        print(f"Saving message: {message_data}")

        result = supabase.table('messages').insert(message_data).execute()

        if result.data:
            print(f"Message saved successfully: {result.data[0]}")
            return jsonify({'success': True, 'message': result.data[0]})
        else:
            print(f"Failed to save message: {result}")
            return jsonify({'error': 'Failed to send message'}), 500

    except Exception as e:
        print(f"Database error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return jsonify({'error': f'Database error: {str(e)}'}), 500

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serve locally stored files (fallback)"""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/get_messages')
def get_messages():
    """FIXED: Get messages using separate queries instead of or_()"""
    try:
        messages = get_chat_messages()

        # Return as JSON for AJAX requests
        return jsonify(messages)

    except Exception as e:
        print(f"Error fetching messages: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return jsonify({'error': f'Failed to fetch messages: {str(e)}'}), 500

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('index'))

# Add health check endpoint
@app.route('/health')
def health_check():
    try:
        # Test database connection
        result = supabase.table('messages').select('id').limit(1).execute()
        return jsonify({'status': 'healthy', 'database': 'connected'})
    except Exception as e:
        return jsonify({'status': 'unhealthy', 'error': str(e)}), 500

# Error handlers
@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': 'File too large. Maximum size is 16MB.'}), 413

@app.errorhandler(500)
def internal_error(e):
    return jsonify({'error': 'Internal server error'}), 500

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

if __name__ == '__main__':
    print("Starting Velvet Chat application...")
    print(f"Upload folder: {UPLOAD_FOLDER}")
    print(f"Supabase URL: {SUPABASE_URL}")

    # Test Supabase connection on startup
    try:
        test_result = supabase.table('messages').select('id').limit(1).execute()
        print("✓ Supabase connection successful")
    except Exception as e:
        print(f"⚠ Supabase connection warning: {e}")

    app.run(debug=True, host='0.0.0.0', port=5000)
