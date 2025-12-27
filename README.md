# 🤖 WhatsApp MongoDB ReAct Chatbot

A self-correcting, natural language to MongoDB query chatbot with WhatsApp integration, whitelist authentication, and optimized performance. Built with LangGraph, Azure OpenAI, and MongoDB.

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-green.svg)
![LangGraph](https://img.shields.io/badge/LangGraph-ReAct-purple.svg)
![WhatsApp](https://img.shields.io/badge/WhatsApp-Business%20API-25D366.svg)
![Azure OpenAI](https://img.shields.io/badge/Azure-OpenAI-0078D4.svg)

## ✨ Features

- **🔄 Self-Correcting Queries**: Automatically retries up to 5 times if a query fails
- **🧠 Schema Auto-Discovery**: Learns your database structure automatically
- **🔗 Cross-Collection Lookups**: Handles `$lookup` for related data across collections
- **📱 WhatsApp Integration**: Connect via WhatsApp Business API
- **🔒 Whitelist Authentication**: Only authorized phone numbers can access
- **⚡ Optimized Performance**: Query caching, pre-built pipelines, smart formatting
- **📅 Natural Date Parsing**: "last 7 days", "this month", "last Monday"
- **🎯 Smart Response Formatting**: LLM-powered natural language responses

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     USER (WhatsApp)                              │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                   WHITELIST AUTH CHECK                           │
│              Is phone number authorized? ───────► 🚫 Access Denied│
└─────────────────────────────────┬───────────────────────────────┘
                                  │ ✅ Authorized
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     QUERY OPTIMIZATION                           │
│  ┌──────────┐    ┌──────────────┐    ┌─────────────────┐        │
│  │  Cache   │───►│  Pre-built   │───►│  LLM Pipeline   │        │
│  │  Check   │    │  Pipelines   │    │  Generation     │        │
│  └──────────┘    └──────────────┘    └─────────────────┘        │
│     ⚡ 5ms          ⚡ 300ms              🤖 2-3 sec              │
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
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                   LLM RESPONSE FORMATTER                         │
│          Raw Results → Natural Language Response                 │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     USER (WhatsApp)                              │
│   📋 *Sales Orders* (34 total)                                   │
│   1. SO25110001 - A.F HUSSAIN - AED 150.00                      │
│   2. SO25110002 - GRANDWELD - AED 250.00                        │
└─────────────────────────────────────────────────────────────────┘
```

## 📁 Project Structure

```
whatsapp_mongo_bot/
├── app.py                      # Main Flask application entry point
├── config.py                   # Configuration management
├── routes.py                   # Flask routes with whitelist auth
├── chat_engine.py              # Backward compatible wrapper
├── requirements.txt            # Python dependencies
├── .env                        # Environment variables
├── README.md                   # This file
│
├── core/                       # Core chatbot logic
│   ├── __init__.py
│   ├── react_agent.py          # Main ReAct agent (LangGraph)
│   ├── react_agent_fast.py     # Optimized version with caching
│   ├── schema_discovery.py     # Auto-discover DB schema
│   ├── mongo_encoder.py        # JSON encoding for MongoDB types
│   └── response_formatter.py   # LLM-powered response formatting
│
├── services/                   # External service integrations
│   ├── __init__.py
│   ├── whatsapp_service.py     # WhatsApp Cloud API
│   ├── session_manager.py      # User session management
│   └── chatbot_service.py      # Chatbot singleton
│
├── auth/                       # Authentication
│   ├── __init__.py
│   └── whitelist.py            # Phone number whitelist
│
└── utils/                      # Utility modules
    ├── __init__.py
    ├── logger.py               # Logging configuration
    ├── date_helper.py          # Natural date parsing
    └── message_formatter.py    # WhatsApp message formatting
```

## ⏱️ Performance Metrics

| Scenario | Response Time | Description |
|----------|---------------|-------------|
| Cache hit | **< 50ms** | Repeated queries |
| Pre-built pipeline | **0.2 - 0.5 sec** | Common query patterns |
| Simple format | **1.5 - 2.5 sec** | Skip LLM formatting |
| Full LLM flow | **3 - 4 sec** | Complex queries |
| With retry | **4 - 7 sec** | Self-correction needed |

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
# =============================================================================
# MongoDB (Required)
# =============================================================================
MONGODB_URI=mongodb+srv://username:password@cluster.mongodb.net/
DATABASE_NAME=your_database

# =============================================================================
# Azure OpenAI (Required)
# =============================================================================
AZURE_OPENAI_API_KEY=your_api_key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_VERSION=2024-12-01-preview

# =============================================================================
# WhatsApp (Optional - for WhatsApp integration)
# =============================================================================
WHATSAPP_TOKEN=your_whatsapp_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
VERIFY_TOKEN=your_custom_verify_token

# =============================================================================
# Whitelist Authentication
# =============================================================================
# Enable/disable whitelist (true/false)
WHITELIST_ENABLED=true

# Whitelisted phone numbers (comma-separated)
# Include country code, no + or spaces
WHATSAPP_WHITELIST=919876543210,918765432109,917654321098

# =============================================================================
# Agent Settings
# =============================================================================
MAX_ATTEMPTS=5
SAMPLE_DOCS_COUNT=3

# =============================================================================
# Server Settings
# =============================================================================
PORT=5000
HOST=0.0.0.0
DEBUG=false
FLASK_SECRET_KEY=your-secret-key-change-this
```

### 4. Run the Chatbot

```bash
python app.py
```

Output:
```
============================================================
🤖 WHATSAPP MONGODB REACT CHATBOT
   Natural language to MongoDB queries
============================================================
📦 Initializing chatbot...
✅ MongoDB connected
✅ Schema discovered: 5 collections
✅ LLM initialized
✅ Response formatter initialized
✅ Whitelist auth: 3 numbers, enabled=True
✅ Routes registered
🚀 Server running on http://0.0.0.0:5000
============================================================
```

## 💬 Query Examples

### Basic Queries
```
Show all sales orders
Show all customers
Find order SO25110012
Show orders with status delivered
List all collection names
```

### Date-Based Queries
```
Show orders from last 7 days
Sales orders this month
Orders from last Monday to today
Show invoices from November
Yesterday's orders
```

### Aggregation Queries
```
Highest sales order this month
Total sales this month
Average order value in last 30 days
Count of orders by status
Top 5 customers by total sales
```

### Complex Multi-Condition Queries
```
Show pending orders with grand total above 100
Find all orders for customer AARAF
Show orders grouped by customer name with total amount
Show all orders except delivered ones
For invoice IPI25120001, show total by product
```

### Meta Queries
```
Give all collection names
Show database schema
Fields in salesorders
What database is this
```

## 🔒 Whitelist Authentication

### Configuration

In `.env`:
```env
WHITELIST_ENABLED=true
WHATSAPP_WHITELIST=919876543210,918765432109
```

### Admin API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/admin/whitelist` | GET | View whitelist status |
| `/admin/whitelist/add` | POST | Add phone number(s) |
| `/admin/whitelist/remove` | POST | Remove phone number |
| `/admin/whitelist/toggle` | POST | Enable/disable whitelist |
| `/admin/unauthorized-attempts` | GET | View blocked attempts |

### Admin API Examples

```bash
# View whitelist
curl http://localhost:5000/admin/whitelist

# Add single number
curl -X POST http://localhost:5000/admin/whitelist/add \
  -H "Content-Type: application/json" \
  -d '{"number": "919876543210"}'

# Add multiple numbers
curl -X POST http://localhost:5000/admin/whitelist/add \
  -H "Content-Type: application/json" \
  -d '{"numbers": ["919876543210", "918765432109"]}'

# Remove number
curl -X POST http://localhost:5000/admin/whitelist/remove \
  -H "Content-Type: application/json" \
  -d '{"number": "919876543210"}'

# Disable whitelist (allow all)
curl -X POST http://localhost:5000/admin/whitelist/toggle \
  -H "Content-Type: application/json" \
  -d '{"enabled": false}'
```

### Unauthorized User Response
```
🚫 *Access Denied*

Sorry, you are not authorized to use this service.

Please contact the administrator to request access.

Your phone number has been logged.
```

## 🔌 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/webhook` | GET | WhatsApp webhook verification |
| `/webhook` | POST | Receive WhatsApp messages |
| `/chat` | POST | Direct chat API (testing) |
| `/schema` | GET | View database schema |
| `/sessions` | GET | View active sessions |
| `/health` | GET | Full health check |
| `/ready` | GET | Readiness probe |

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
  "response": "📋 *Customers* (14 total)\n\n1. AARAF TRADING\n2. ACC GULF LLC..."
}
```

## 📅 Natural Date Parsing

The chatbot understands various date expressions:

| Expression | Parsed As |
|------------|-----------|
| `last 7 days` | 7 days ago → today |
| `last week` | 7 days ago → today |
| `this week` | Monday → today |
| `this month` | 1st of month → today |
| `last Monday` | Previous Monday → today |
| `since Tuesday` | Tuesday → today |
| `yesterday` | Yesterday only |
| `today` | Today only |
| `from Monday to Friday` | Monday → Friday |
| `last 30 days` | 30 days ago → today |
| `November` | Nov 1 → Nov 30 |

## ⚡ Performance Optimization

### Query Caching
- Results cached for 5 minutes
- Cache key based on query + date range
- Automatic cache eviction (max 100 entries)

### Pre-built Pipelines
These queries skip LLM entirely (~300ms response):

| Query Pattern | Example |
|---------------|---------|
| Show all orders | "show all sales orders" |
| List customers | "show all customers" |
| Count by status | "count orders by status" |
| Highest/Top | "highest sales order" |
| Total/Sum | "total sales this month" |
| Find by ID | "find order SO25110012" |
| Filter by status | "orders with status delivered" |

### Smart Formatting
- Simple results → No LLM formatting (saves 1-2 sec)
- Complex results → LLM formatting for natural response

### To Enable Optimized Version

Update `chat_engine.py`:
```python
# Use optimized version
from core.react_agent_fast import ReActMongoAgent
```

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

# Or deploy to cloud (Heroku, Railway, Render, etc.)
```

## 🧪 Testing

### Test Queries (20 Examples)

```bash
# Basic
Show all sales orders
Show all customers
Find order SO25110012
Show orders with status delivered
List all collection names

# Date-based
Show orders from last 7 days
Sales orders this month
Orders from last Monday to today
Show invoices from November
Yesterday's orders

# Aggregation
Highest sales order this month
Total sales this month
Average order value in last 30 days
Count of orders by status
Top 5 customers by total sales

# Complex
Show pending orders with grand total above 100
Find all orders for customer AARAF
Show orders grouped by customer name with total amount
Show all orders except delivered ones
For invoice IPI25120001, show total by product
```

### Edge Case Testing

```bash
Show me everything                    # Vague query
find CUSTOMER aaraf TRADING          # Mixed case
Show orders for next month           # Future date
What is the average order value      # Calculation
Show all orders except delivered     # Exclusion
```

### API Testing

```bash
# Health check
curl http://localhost:5000/health

# Schema
curl http://localhost:5000/schema

# Chat
curl -X POST http://localhost:5000/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "count all orders"}'
```

## 🐛 Troubleshooting

### "No results found"
- Check if the document ID exists in your database
- Verify field names match your schema
- Try broader search terms

### "Access Denied"
- Add your phone number to whitelist
- Check `WHITELIST_ENABLED` setting
- Verify phone number format (country code, no spaces)

### LLM errors
- Verify Azure OpenAI credentials
- Check deployment name matches your Azure setup
- Ensure API version is compatible

### WhatsApp not receiving messages
- Verify webhook URL is publicly accessible
- Check `VERIFY_TOKEN` matches
- Ensure `WHATSAPP_TOKEN` is valid

### Slow responses
- Enable query caching
- Use optimized `react_agent_fast.py`
- Add MongoDB indexes on frequently queried fields

## 📊 MongoDB Shell Queries (Reference)

```javascript
// Find all orders
db.salesorders.find().pretty()

// Find by status
db.salesorders.find({status: "delivered"}).pretty()

// Count by status
db.salesorders.aggregate([
  {$group: {_id: "$status", count: {$sum: 1}}}
])

// Highest order
db.salesorders.find().sort({grandTotal: -1}).limit(1)

// Date range query
db.salesorders.find({
  orderDate: {
    $gte: ISODate("2025-12-01T00:00:00Z"),
    $lte: ISODate("2025-12-26T23:59:59Z")
  }
})

// Distinct customers
db.salesorders.distinct("customerName")
```

## 🔧 Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_ATTEMPTS` | 5 | Max query retry attempts |
| `SAMPLE_DOCS_COUNT` | 3 | Docs to sample for schema |
| `WHITELIST_ENABLED` | true | Enable phone whitelist |
| `WHATSAPP_WHITELIST` | "" | Comma-separated phone numbers |
| `PORT` | 5000 | Server port |
| `DEBUG` | false | Flask debug mode |

## 🔒 Security Notes

- ⚠️ Never commit `.env` file to git
- ✅ Use environment variables in production
- ✅ Enable whitelist authentication
- ✅ Rotate API keys regularly
- ✅ Implement rate limiting for production
- ✅ Validate WhatsApp webhook signatures

## 📈 Performance Tips

1. **Enable caching** - Use `react_agent_fast.py`
2. **Create MongoDB indexes** - On frequently queried fields
3. **Use pre-built pipelines** - For common query patterns
4. **Skip LLM formatting** - For simple results
5. **Connection pooling** - Already enabled in optimized version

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
- [WhatsApp Business API](https://business.whatsapp.com/) - Messaging platform

---

<p align="center">
  <b>Built with ❤️ for making databases conversational</b>
</p>

<p align="center">
  <i>Transform your MongoDB into a WhatsApp chatbot in minutes!</i>
</p>