
import { useEffect, useState } from "react";
import {
  Send, ShoppingBag, LogOut, Utensils, RefreshCw,
  Mic, Volume2, X, PackageCheck, MapPin, Clock
} from "lucide-react";
import "./App.css";

const API = "http://127.0.0.1:8000";

async function api(path, token, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Something went wrong");
  return data;
}

function App() {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    email: "", password: "", city: "Hyderabad",
    diet: "veg", allergens: "", address: "", budget: 500,
  });
  const [messages, setMessages] = useState([]);
  const [message, setMessage] = useState("");
  const [conversationId, setConversationId] = useState(null);
  const [cart, setCart] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeOrder, setActiveOrder] = useState(null);
  const [showOrderDetails, setShowOrderDetails] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  const voiceSupported = typeof window !== "undefined" &&
    !!(window.SpeechRecognition || window.webkitSpeechRecognition);

  async function authenticate(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/signup";
      const body = mode === "login"
        ? { email: form.email, password: form.password }
        : {
            ...form,
            budget: Number(form.budget),
            allergens: form.allergens.split(",").map(x => x.trim()).filter(Boolean),
          };
      const result = await api(endpoint, null, {
        method: "POST",
        body: JSON.stringify(body),
      });
      localStorage.setItem("token", result.token);
      setToken(result.token);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function refreshCart() {
    if (!token) return;
    try {
      setCart(await api("/api/cart", token));
    } catch (err) {
      setError(err.message);
    }
  }

  async function loadOrder(orderId) {
    try {
      const result = await api(`/api/orders/${orderId}`, token);
      setActiveOrder(result);
      return result;
    } catch (err) {
      setError(err.message);
      return null;
    }
  }

  useEffect(() => {
    if (token) refreshCart();
  }, [token]);

  async function sendMessage(e, text = message) {
    e?.preventDefault();
    const content = text.trim();
    if (!content || loading) return;

    setMessages(prev => [...prev, { role: "user", text: content }]);
    setMessage("");
    setLoading(true);
    setError("");

    try {
      const result = await api("/api/genie/chat", token, {
        method: "POST",
        body: JSON.stringify({
          message: content,
          conversation_id: conversationId,
        }),
      });

      setConversationId(result.conversation_id);

      let reply = result.reply;
      let newOrder = null;

      if (typeof reply === "string") {
        const orderMatch = reply.match(/Order ID:\s*([a-f0-9-]+)/i);
        if (orderMatch) {
          newOrder = await loadOrder(orderMatch[1]);
        }
      }

      if (typeof reply !== "string" && reply?.cart && reply?.confirmation) {
        // Keep order preview structured.
      } else if (typeof reply !== "string" && reply?.cart_id) {
        reply = {
          message: "Dish successfully added to your cart.",
          cart: reply,
        };
      }

      setMessages(prev => [
        ...prev,
        {
          role: "genie",
          text: reply,
          toolCalls: result.tool_calls || [],
          order: newOrder,
        },
      ]);

      if (newOrder) setShowOrderDetails(true);
      await refreshCart();
    } catch (err) {
      setMessages(prev => [...prev, { role: "genie", text: err.message }]);
    } finally {
      setLoading(false);
    }
  }

  async function cancelActiveOrder() {
    if (!activeOrder?.can_cancel) return;
    if (!window.confirm("Are you sure you want to cancel this order?")) return;

    try {
      await api(`/api/orders/${activeOrder.order_id}/cancel`, token, {
        method: "POST",
      });
      await loadOrder(activeOrder.order_id);
    } catch (err) {
      setError(err.message);
      await loadOrder(activeOrder.order_id);
    }
  }

  function startVoiceInput() {
  const Recognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!Recognition) {
    setError("Speech recognition is not supported in this browser.");
    return;
  }

  const recognition = new Recognition();

  recognition.lang = "en-IN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    setListening(true);
    setError("");
  };

  recognition.onend = () => {
    setListening(false);
  };

  recognition.onerror = event => {
    setListening(false);

    if (event.error === "network") {
      setError("Speech service unavailable. Please try Chrome.");
    } else if (event.error !== "no-speech") {
      setError(`Microphone error: ${event.error}`);
    }
  };

  recognition.onresult = event => {
    let transcript = "";

    for (let i = 0; i < event.results.length; i++) {
      transcript += event.results[i][0].transcript + " ";
    }

    setMessage(transcript.trim());
  };

  recognition.start();
}
  function speakReply(text) {
    if (!("speechSynthesis" in window)) {
      setError("Speech playback is not supported in this browser.");
      return;
    }
    window.speechSynthesis.cancel();
    const plainText = typeof text === "string"
      ? text
      : text?.message || JSON.stringify(text);

    const utterance = new SpeechSynthesisUtterance(plainText);
    utterance.lang = "en-IN";
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utterance);
  }

  function logout() {
    window.speechSynthesis?.cancel();
    localStorage.removeItem("token");
    setToken("");
    setMessages([]);
    setCart(null);
    setActiveOrder(null);
    setConversationId(null);
  }

  function renderReply(reply) {
    if (typeof reply === "string") return <p>{reply}</p>;

    if (reply?.cart && reply?.confirmation) {
      return (
        <div>
          <p>{reply.message}</p>
          <CartDetails cart={reply.cart} />
          <div className="actions">
            <button onClick={() => sendMessage(null, "yes")}>Confirm order</button>
            <button className="secondary" onClick={() => sendMessage(null, "no")}>Cancel</button>
          </div>
        </div>
      );
    }

    if (reply?.cart_id && reply?.items) {
      return (
        <div>
          <p>Dish successfully added to your cart.</p>
          <CartDetails cart={reply} />
        </div>
      );
    }

    if (reply?.cart && reply?.message) {
      return (
        <div>
          <p>{reply.message}</p>
          <CartDetails cart={reply.cart} />
        </div>
      );
    }

    if (reply?.restaurants) {
      return (
        <div>
          <p>Found {reply.count} restaurants:</p>
          {reply.restaurants.map(r => (
            <div className="result-item" key={r.id}>
              <strong>{r.name}</strong>
              <span>{r.cuisine} · ⭐ {r.rating} · {r.id}</span>
              <button className="small-button"
                onClick={() => sendMessage(null, `Show menu for ${r.id}`)}>
                View menu
              </button>
            </div>
          ))}
        </div>
      );
    }

    if (reply?.dishes) {
      return (
        <div>
          <strong>{reply.restaurant?.name || reply.restaurant}</strong>
          {reply.dishes.map(d => (
            <div className="result-item" key={d.id}>
              <strong>{d.name}</strong>
              <span>₹{d.price} · {d.veg_type} · {d.id}</span>
              <button className="small-button"
                onClick={() => sendMessage(null, `Add ${d.id} to my cart`)}>
                Add
              </button>
            </div>
          ))}
          <small>{reply.excluded_dish_count} dishes excluded by dietary safety filters.</small>
        </div>
      );
    }

    return <pre className="reply-json">{JSON.stringify(reply, null, 2)}</pre>;
  }

  if (!token) {
    return (
      <main className="auth-page">
        <form className="auth-card" onSubmit={authenticate}>
          <div className="brand"><Utensils size={28} /> Twiggy Genie</div>
          <h1>{mode === "login" ? "Welcome back" : "Create your account"}</h1>
          <p>Good food, ordered intelligently.</p>

          <label>Email</label>
          <input type="email" required value={form.email}
            onChange={e => setForm({ ...form, email: e.target.value })} />

          <label>Password</label>
          <input type="password" minLength={8} required value={form.password}
            onChange={e => setForm({ ...form, password: e.target.value })} />

          {mode === "signup" && <>
            <label>City</label>
            <input required value={form.city}
              onChange={e => setForm({ ...form, city: e.target.value })} />
            <label>Diet</label>
            <select value={form.diet}
              onChange={e => setForm({ ...form, diet: e.target.value })}>
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>
            <label>Allergens (comma-separated)</label>
            <input placeholder="peanut, milk" value={form.allergens}
              onChange={e => setForm({ ...form, allergens: e.target.value })} />
            <label>Delivery address (optional)</label>
            <input value={form.address}
              onChange={e => setForm({ ...form, address: e.target.value })} />
            <label>Default budget (₹)</label>
            <input type="number" min="1" value={form.budget}
              onChange={e => setForm({ ...form, budget: e.target.value })} />
          </>}

          {error && <p className="error">{error}</p>}
          <button className="primary-button" disabled={loading}>
            {loading ? "Please wait..." : mode === "login" ? "Login" : "Sign up"}
          </button>
          <p className="switch-mode">
            {mode === "login" ? "New here?" : "Already registered?"}
            <button type="button" onClick={() => {
              setMode(mode === "login" ? "signup" : "login");
              setError("");
            }}>
              {mode === "login" ? "Create account" : "Login"}
            </button>
          </p>
        </form>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand"><Utensils size={25} /> Twiggy Genie</div>
        <div className="header-actions">
          {activeOrder && (
            <button className="icon-button order-notice"
              onClick={() => setShowOrderDetails(true)}>
              <PackageCheck size={18} /> Order {activeOrder.status}
            </button>
          )}
          <button className="icon-button" onClick={refreshCart}>
            <RefreshCw size={17} /> Refresh cart
          </button>
          <button className="icon-button" onClick={logout}>
            <LogOut size={17} /> Logout
          </button>
        </div>
      </header>

      <div className="workspace">
        <section className="chat-panel">
          <div className="panel-heading">
            <div>
              <h2>Genie Assistant</h2>
              <p>Tell me what you'd like to eat.</p>
            </div>
            <span className="online-dot">● Online</span>
          </div>

          <div className="messages">
            {messages.length === 0 && (
              <div className="welcome">
                <div className="welcome-icon">🍜</div>
                <h2>What are you craving today?</h2>
                <p>Ask Genie to find restaurants, explore menus, or order food.</p>
                <div className="suggestions">
                  {["Find vegetarian restaurants in Hyderabad", "Show my cart", "Find food under ₹300"].map(s => (
                    <button key={s} onClick={() => sendMessage(null, s)}>{s}</button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, i) => (
              <div className={`message ${m.role}`} key={i}>
                <div className="message-label">{m.role === "genie" ? "GENIE" : "YOU"}</div>
                {renderReply(m.text)}
                {m.role === "genie" && (
                  <button className="speak-button" onClick={() => speakReply(m.text)}
                    title="Read response aloud">
                    <Volume2 size={16} /> Listen
                  </button>
                )}
                {m.toolCalls?.length > 0 && (
                  <details className="tool-details">
                    <summary>Tool activity ({m.toolCalls.length})</summary>
                    <pre>{JSON.stringify(m.toolCalls, null, 2)}</pre>
                  </details>
                )}
              </div>
            ))}
            {loading && <div className="typing">Genie is thinking...</div>}
          </div>

          {error && <p className="error inline-error">{error}</p>}

          <form className="chat-input" onSubmit={sendMessage}>
            <input value={message} onChange={e => setMessage(e.target.value)}
              placeholder={listening ? "Listening..." : "Ask Genie anything..."}
              disabled={loading} />
            <button type="button"
              className={`icon-button mic-button ${listening ? "listening" : ""}`}
              onClick={startVoiceInput} disabled={!voiceSupported}
              title="Speak to Genie">
              <Mic size={19} />
            </button>
            <button disabled={loading || !message.trim()}>
              <Send size={19} />
            </button>
          </form>
        </section>

        <aside className="cart-panel">
          <div className="cart-heading">
            <h2><ShoppingBag size={21} /> Your cart</h2>
            <span>{cart?.items?.length || 0} items</span>
          </div>
          {cart?.items?.length ? <CartDetails cart={cart} /> : (
            <div className="empty-cart">
              <ShoppingBag size={38} />
              <p>Your cart is empty</p>
              <small>Ask Genie to find something delicious.</small>
            </div>
          )}
          {cart?.items?.length > 0 && (
            <button className="primary-button checkout-button"
              onClick={() => sendMessage(null, "Preview my order")}>
              Review order
            </button>
          )}
          <div className="cart-tip">
            <strong>Dietary safety enabled</strong>
            <p>Genie checks your dietary preferences and allergens before adding dishes.</p>
          </div>
        </aside>
      </div>

      {showOrderDetails && activeOrder && (
        <div className="modal-backdrop" onClick={() => setShowOrderDetails(false)}>
          <section className="order-modal" onClick={e => e.stopPropagation()}>
            <div className="modal-heading">
              <div>
                <span className="order-success"><PackageCheck size={19} /> Order details</span>
                <h2>Your order</h2>
              </div>
              <button className="close-button" onClick={() => setShowOrderDetails(false)}>
                <X size={21} />
              </button>
            </div>

            <div className="status-banner">
              <span>Current status</span>
              <strong>{activeOrder.status}</strong>
            </div>

            <div className="order-meta">
              <p><strong>Order ID</strong><span>{activeOrder.order_id}</span></p>
              <p><strong>Restaurant</strong><span>{activeOrder.restaurant || "Restaurant"}</span></p>
              <p><strong>Date</strong><span>{new Date(activeOrder.created_at).toLocaleString("en-IN")}</span></p>
              <p><strong>Delivery address</strong><span>{activeOrder.delivery_address || "Not provided"}</span></p>
            </div>

            <h3>Items ordered</h3>
            {activeOrder.items?.map((item, i) => (
              <div className="cart-item" key={i}>
                <div>
                  <strong>{item.dish_name}</strong>
                  <small>Qty: {item.quantity} × ₹{item.unit_price}</small>
                </div>
                <strong>₹{item.subtotal}</strong>
              </div>
            ))}

            <div className="cart-total">
              <strong>Total paid</strong>
              <strong>₹{activeOrder.total}</strong>
            </div>

            <h3>Order progress</h3>
            <div className="order-timeline">
              {activeOrder.timeline?.map(stage => (
                <div className={`timeline-stage ${stage.completed ? "completed" : ""}`}
                  key={stage.status}>
                  <span className="timeline-dot" />
                  <span>{stage.status.replaceAll("_", " ")}</span>
                </div>
              ))}
              {activeOrder.status === "CANCELLED" && (
                <div className="timeline-stage cancelled">CANCELLED</div>
              )}
            </div>

            <button className="primary-button"
              onClick={() => loadOrder(activeOrder.order_id)}>
              <RefreshCw size={16} /> Refresh order status
            </button>

            <button className="cancel-order-button"
              disabled={!activeOrder.can_cancel}
              onClick={cancelActiveOrder}>
              {activeOrder.can_cancel ? "Cancel order" : "Cancellation unavailable"}
            </button>
          </section>
        </div>
      )}
    </main>
  );
}

function CartDetails({ cart }) {
  return (
    <div className="cart-details">
      {cart.items?.map((item, i) => (
        <div className="cart-item" key={item.id || item.dish_id || i}>
          <div>
            <strong>{item.dish_name || item.name || item.dish_id}</strong>
            <small>Qty: {item.quantity}</small>
          </div>
          <strong>₹{item.subtotal ?? (Number(item.unit_price) * item.quantity).toFixed(2)}</strong>
        </div>
      ))}
      <div className="cart-total">
        <span>Total</span>
        <strong>₹{cart.total}</strong>
      </div>
    </div>
  );
}

export default App;
