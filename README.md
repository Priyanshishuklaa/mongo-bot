# 🤖 MongoDB ReAct Chatbot

A self-correcting, natural language to MongoDB query chatbot with WhatsApp integration. Built with LangGraph, Azure OpenAI, and MongoDB.

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-green.svg)
![LangGraph](https://img.shields.io/badge/LangGraph-ReAct-purple.svg)
![WhatsApp](https://img.shields.io/badge/WhatsApp-Business%20API-25D366.svg)

## ✨ Features

- **🔄 Self-Correcting Queries**: Automatically retries up to 5 times if a query fails
- **🧠 Schema Auto-Discovery**: Learns your database structure automatically
- **🔗 Cross-Collection Lookups**: Handles `$lookup` for related data across collections
- **📱 WhatsApp Integration**: Connect via WhatsApp Business API
- **💾 Persistent Memory**: Conversation history saved to MongoDB
- **🎯 Intent Detection**: Understands "full details", "grouped by", etc.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER QUERY                                │
│                "Show product details for invoice IPI25120001"    │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     ReAct Agent Loop                             │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐                   │
│  │  THINK   │───▶│ EXECUTE  │───▶│ EVALUATE │                   │
│  │          │    │          │    │          │                   │
│  │ Generate │    │ Run on   │    │ Check    │                   │
│  │ Pipeline │    │ MongoDB  │    │ Results  │                   │
│  └──────────┘    └──────────┘    └────┬─────┘                   │
│       ▲                               │                          │
│       │         ┌──────────┐          │                          │
│       └─────────│  RETRY   │◀─────────┘ Failed?                  │
│                 │ (up to 5x)│                                    │
│                 └──────────┘                                     │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FORMATTED RESPONSE                           │
│  "Found 5 results: Product: Gear Puller, Price: $18.50..."      │
└─────────────────────────────────────────────────────────────────┘
```

## 📁 Project Structure

```
whatsapp_mongo_bot/
├── chat_4.py           # Main ReAct chatbot agent
├── memory_saver.py     # MongoDB persistent memory
├── app.py              # Flask server + WhatsApp webhook
├── .env                # Environment variables
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

## 🚀 Quick Start

### 1. Clone & Install Dependencies

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Create `requirements.txt`

```txt
flask>=2.0.0
flask-cors>=3.0.0
python-dotenv>=1.0.0
requests>=2.28.0
pymongo>=4.0.0
langchain>=0.1.0
langchain-openai>=0.0.5
langchain-core>=0.1.0
langgraph>=0.0.20
```

### 3. Create `.env` File

```env
# MongoDB
MONGODB_URI=mongodb+srv://user:password@cluster.mongodb.net/database
DATABASE_NAME=your_database_name

# Azure OpenAI
AZURE_OPENAI_API_KEY=your_api_key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_VERSION=2024-12-01-preview

# WhatsApp (optional)
WHATSAPP_TOKEN=your_whatsapp_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
VERIFY_TOKEN=your_custom_verify_token

# Memory Settings
USE_PERSISTENT_MEMORY=true
MEMORY_COLLECTION=chatbot_memory
CONVERSATION_COLLECTION=conversation_history

# ReAct Settings
MAX_ATTEMPTS=5
SAMPLE_DOCS_COUNT=3

# Server
PORT=5000
FLASK_SECRET_KEY=your-secret-key
```

### 4. Run the Chatbot

**CLI Mode (for testing):**
```bash
python chat_4.py
```

**Server Mode (with WhatsApp):**
```bash
python app.py
```

## 💬 Usage Examples

### Basic Queries

```
You: Show all customers
You: Find delivery DEL25110001
You: List orders with status pending
You: Count invoices by customer
```

### Full Details Queries

```
You: Show full details of invoice IPI25120001
You: Give me complete information about order SO25110001
You: Show everything about customer CUST001
```

### Cross-Collection Queries

```
You: Show product details for items in invoice IPI25120001
You: Get customer information for delivery DEL25110001
You: Show supplier details for purchase order PO25120001
```

### Aggregation Queries

```
You: Show total sales grouped by category
You: Count orders by status
You: Top 5 customers by purchase value
You: Average order value per month
```

## 🔌 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/webhook` | GET | WhatsApp webhook verification |
| `/webhook` | POST | Receive WhatsApp messages |
| `/chat` | POST | Direct chat API (no WhatsApp) |
| `/health` | GET | Health check |
| `/stats` | GET | Session statistics |
| `/schema` | GET | View database schema |
| `/clear_session/<phone>` | POST | Clear user session |

### Test Chat API

```bash
curl -X POST http://localhost:5000/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "show all customers", "thread_id": "test_session"}'
```

### Response Format

```json
{
  "status": "success",
  "query": "show all customers",
  "response": "*Your Question:* show all customers\n*Found 10 result(s)..."
}
```

## 💾 Memory System

The chatbot uses MongoDB for persistent storage of conversation history and agent state.

### Collections Created Automatically

| Collection | Purpose |
|------------|---------|
| `chatbot_memory` | LangGraph state checkpoints |
| `conversation_history` | Full chat messages with metadata |

### Conversation History Schema

```javascript
{
  "_id": ObjectId("..."),
  "thread_id": "whatsapp_919876543210_abc123",
  "user_id": "919876543210",
  "role": "user",  // or "assistant"
  "content": "Show all invoices",
  "metadata": {
    "collection": "salesinvoices",
    "result_count": 10,
    "attempts": 1
  },
  "created_at": ISODate("2024-01-15T10:30:00Z")
}
```

### Memory Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    MONGODB PERSISTENT MEMORY                 │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────────┐     ┌─────────────────────────────┐    │
│  │  MongoDBSaver   │────►│ chatbot_memory collection   │    │
│  │  (LangGraph)    │     │ - thread_id                 │    │
│  └─────────────────┘     │ - checkpoint data           │    │
│                          │ - created_at                │    │
│                          └─────────────────────────────┘    │
│                                                              │
│  ┌─────────────────┐     ┌─────────────────────────────┐    │
│  │ConversationMemory────►│ conversation_history        │    │
│  │  (Chat History) │     │ - thread_id, user_id        │    │
│  └─────────────────┘     │ - role, content             │    │
│                          │ - metadata, created_at      │    │
│                          └─────────────────────────────┘    │
│                                                              │
│  ✅ Survives server restarts                                 │
│  ✅ Queryable conversation history                           │
│  ✅ User pattern analysis                                    │
└─────────────────────────────────────────────────────────────┘
```

### Memory Methods

```python
# Get conversation history
history = chatbot.get_conversation_history(thread_id="user_123", limit=20)

# Clear conversation
chatbot.clear_conversation(thread_id="user_123")

# Chat with user tracking
response = chatbot.chat(
    query="Show all invoices",
    thread_id="whatsapp_919876543210",
    user_id="919876543210"
)
```

## 🔧 Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_ATTEMPTS` | 5 | Max query retry attempts |
| `SAMPLE_DOCS_COUNT` | 3 | Docs to sample for schema discovery |
| `USE_PERSISTENT_MEMORY` | true | Enable MongoDB memory |
| `MEMORY_COLLECTION` | chatbot_memory | LangGraph checkpoints collection |
| `CONVERSATION_COLLECTION` | conversation_history | Chat history collection |

## 📱 WhatsApp Setup

### 1. Create Meta Developer Account
- Go to [developers.facebook.com](https://developers.facebook.com)
- Create a new app with WhatsApp product

### 2. Configure Webhook
- URL: `https://your-domain.com/webhook`
- Verify Token: Same as `VERIFY_TOKEN` in `.env`
- Subscribe to: `messages`

### 3. Get Credentials
- Copy the WhatsApp token
- Copy the Phone Number ID
- Add to `.env` file

### 4. Deploy
```bash
# Using ngrok for local testing
ngrok http 5000

# Or deploy to cloud (Heroku, Railway, etc.)
```

## 🧪 Testing

### Test Schema Discovery
```bash
python chat_4.py
> schema
```

### Test Specific Query
```bash
python chat_4.py
> Show customer name for delivery DEL25110001
```

### Test via API
```bash
# Health check
curl http://localhost:5000/health

# Chat
curl -X POST http://localhost:5000/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "count all orders"}'
```

## 🐛 Troubleshooting

### "No results found"
- Check if the document ID exists in your database
- Run `schema` command to see actual field names
- Document IDs are usually in `invoiceNumber`, `orderNumber`, `deliveryNumber` (NOT `name`)

### "Collection not found"
- Collection names are case-sensitive
- Run `schema` to see available collections

### "LLM parse error"
- Verify Azure OpenAI credentials
- Check deployment name matches your Azure setup
- Ensure API version is compatible

### Memory not persisting
- Set `USE_PERSISTENT_MEMORY=true` in `.env`
- Verify MongoDB connection string
- Ensure `memory_saver.py` is in the same directory as `chat_4.py`

### WhatsApp not receiving messages
- Verify webhook URL is accessible publicly
- Check `VERIFY_TOKEN` matches in Meta dashboard and `.env`
- Ensure `WHATSAPP_TOKEN` is valid and not expired

## 📊 How the ReAct Loop Works

```
Query: "Show customer for delivery DEL25110001"

Attempt 1:
  💭 Thought: "Looking for delivery by name field..."
  📝 Pipeline: [{"$match": {"name": "DEL25110001"}}]
  ❌ 0 results - field name was wrong
  
Attempt 2:
  💭 Thought: "name didn't work, schema shows 'deliveryNumber' field..."
  📝 Pipeline: [{"$match": {"deliveryNumber": "DEL25110001"}}]
  ✅ 1 result found!
  
Output: 
  *Delivery Number:* DEL25110001
  *Customer Name:* GRANDWELD LLC
  *Status:* delivered
```

## 🎯 Intent Detection

The chatbot automatically detects user intent:

| Intent | Trigger Phrases | Behavior |
|--------|-----------------|----------|
| Full Details | "full details", "complete info", "everything about" | No `$project`, returns full document |
| Cross-Collection | "product details for items in", "customer info for" | Uses `$lookup` to join collections |
| Grouping | "grouped by", "by category", "per customer" | Uses `$group` with proper field naming |

## 🔒 Security Notes

- ⚠️ Never commit `.env` file to git
- Use environment variables in production
- Rotate API keys regularly
- Implement rate limiting for production
- Validate WhatsApp webhook signatures

## 📈 Performance Tips

- Create indexes on frequently queried fields
- Use `$limit` in aggregation pipelines
- Enable MongoDB connection pooling
- Schema discovery is cached automatically
- Adjust `MAX_ATTEMPTS` based on query complexity (3-5 recommended)

## 📄 Files Description

| File | Description |
|------|-------------|
| `chat_4.py` | Main ReAct agent with LangGraph, handles query generation and self-correction |
| `memory_saver.py` | MongoDB-based persistent memory for LangGraph checkpoints and conversation history |
| `app.py` | Flask server with WhatsApp webhook integration and REST API endpoints |
| `.env` | Environment variables (create from template above) |

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Commit (`git commit -m 'Add amazing feature'`)
5. Push (`git push origin feature/amazing-feature`)
6. Open a Pull Request

## 📄 License

MIT License - feel free to use for personal or commercial projects.

## 🙏 Acknowledgments

- [LangChain](https://langchain.com/) - LLM framework
- [LangGraph](https://github.com/langchain-ai/langgraph) - Agent orchestration
- [MongoDB](https://mongodb.com/) - Database
- [Azure OpenAI](https://azure.microsoft.com/en-us/products/ai-services/openai-service) - LLM provider
- [Flask](https://flask.palletsprojects.com/) - Web framework

---

<p align="center">
  <b>Built with ❤️ for making databases conversational</b>
</p>
