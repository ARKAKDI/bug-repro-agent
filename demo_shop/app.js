// Pinecone Supply: a tiny shop used as a target for bug reproduction.
// It contains four deliberate bugs, marked with "SEEDED BUG".

const PRODUCTS = [
  { id: "mug", name: "Enamel mug", price: 12.0 },
  { id: "lamp", name: "Camp lamp", price: 24.5 },
  { id: "socks", name: "Wool socks", price: 9.0 },
];

const state = { cart: [], discountRate: 0 };

const $ = (sel) => document.querySelector(sel);
const money = (n) => `$${n.toFixed(2)}`;

function renderProducts() {
  const list = $("#products");
  for (const p of PRODUCTS) {
    const li = document.createElement("li");
    li.innerHTML = `<span>${p.name} <small>${money(p.price)}</small></span>
      <button data-testid="add-${p.id}">Add to cart</button>`;
    li.querySelector("button").addEventListener("click", () => addToCart(p.id));
    list.appendChild(li);
  }
}

function addToCart(id) {
  const line = state.cart.find((l) => l.id === id);
  if (line) line.qty += 1;
  else state.cart.push({ id, qty: 1 });
  renderCart();
}

function lineTotal(line) {
  const p = PRODUCTS.find((x) => x.id === line.id);
  return p.price * line.qty;
}

function subtotal() {
  return state.cart.reduce((sum, l) => sum + lineTotal(l), 0);
}

function renderTotals() {
  const sub = subtotal();
  const discount = sub * state.discountRate;
  $('[data-testid="discount"]').textContent = money(discount);
  $('[data-testid="cart-total"]').textContent = money(sub - discount);
}

function renderCart() {
  const body = $("#cart tbody");
  body.innerHTML = "";
  for (const line of state.cart) {
    const p = PRODUCTS.find((x) => x.id === line.id);
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${p.name}</td>
      <td><input type="number" min="1" value="${line.qty}" aria-label="Quantity of ${p.name}" data-testid="qty-${p.id}"></td>
      <td data-testid="line-total-${p.id}">${money(lineTotal(line))}</td>
      <td><button data-testid="remove-${p.id}">Remove</button></td>`;
    tr.querySelector("input").addEventListener("change", (e) => {
      line.qty = Math.max(1, parseInt(e.target.value, 10) || 1);
      tr.querySelector(`[data-testid="line-total-${p.id}"]`).textContent = money(lineTotal(line));
      // SEEDED BUG 1: the cart total is not recalculated after a quantity change.
    });
    tr.querySelector("button").addEventListener("click", () => removeFromCart(p.id));
    body.appendChild(tr);
  }
  renderTotals();
}

function removeFromCart(id) {
  state.cart = state.cart.filter((l) => l.id !== id);
  // SEEDED BUG 2: removing the last item reads state.cart[0] and throws,
  // so the "empty cart" message never appears and the totals stay stale.
  const first = state.cart[0];
  console.debug("first item left:", first.id);
  $("#empty").hidden = state.cart.length > 0;
  renderCart();
}

$('[data-testid="apply-coupon"]').addEventListener("click", () => {
  const code = $("#coupon").value.trim().toUpperCase();
  const msg = $("#coupon-msg");
  if (code === "SAVE10") {
    // SEEDED BUG 3: clicking Apply twice stacks the discount (10% + 10%).
    state.discountRate += 0.1;
    msg.textContent = "Coupon applied: 10% off";
    msg.className = "ok";
  } else {
    msg.textContent = "Unknown coupon";
    msg.className = "error";
  }
  renderTotals();
});

$("#checkout").addEventListener("submit", (e) => {
  e.preventDefault();
  const email = $("#email").value.trim();
  const msg = $("#form-msg");
  // SEEDED BUG 4: the pattern rejects valid addresses with "+" (name+tag@example.com).
  const valid = /^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(email);
  if (!state.cart.length) {
    msg.textContent = "Add something to your cart first.";
    msg.className = "error";
  } else if (!valid) {
    msg.textContent = "Please enter a valid email address.";
    msg.className = "error";
  } else {
    msg.textContent = `Order placed! Confirmation sent to ${email}.`;
    msg.className = "ok";
  }
});

renderProducts();
renderCart();
