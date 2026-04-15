from pymongo.mongo_client import MongoClient
from pymongo.server_api import ServerApi
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Global database connection handles
client = None
db = None

# Initialise the database connection
def initialize_db():
    global client, db
    
    # Read the MongoDB connection string
    mongo_uri = os.getenv('MONGO_URI', 'mongodb://localhost:27017/chatgpt_clone')
    
    # Detect whether this is a local connection that does not require TLS
    is_local = 'localhost' in mongo_uri or '127.0.0.1' in mongo_uri
    
    if is_local:
        # Local connection without TLS
        client = MongoClient(mongo_uri)
    else:
        # Remote connection (for example MongoDB Atlas) with TLS enabled
        client = MongoClient(
            mongo_uri, 
            server_api=ServerApi('1'),
            tls=True,
            tlsAllowInvalidCertificates=True
        )
    
    # Connect to the application database
    db = client['chatgpt_clone']
    
    try:
        # Send a ping command to verify connectivity
        client.admin.command('ping')
        print("Pinged your deployment. You successfully connected to MongoDB!")
    except Exception as e:
        print(e)

# Return the database instance
def get_db():
    global db
    if db is None:
        initialize_db()
    return db

# Return a specific collection handle
def get_collection(collection_name):
    database = get_db()
    return database[collection_name]
