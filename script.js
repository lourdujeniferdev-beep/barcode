const endpoint = `${window.location.origin}/api/products`;
const usersEndpoint = `${window.location.origin}/api/users`;
const form = document.getElementById("product-form");
const tableBody = document.getElementById("products-body");
const usersBody = document.getElementById("users-body");
const statusEl = document.getElementById("form-status");
const endpointLabel = document.getElementById("endpoint-url");
const formTitle = document.getElementById("form-title");
const formSubtitle = document.getElementById("form-subtitle");
const submitButton = document.getElementById("submit-button");
const cancelButton = document.getElementById("cancel-button");
let editingProductId = null;
let productsById = {};

// Read access token stored after login (frontend should save token to localStorage)
function getAuthToken() {
    return localStorage.getItem('access_token') || null;
}

function getAuthHeaders(extra) {
    const headers = Object.assign({}, extra || {});
    const token = getAuthToken();
    if (token) headers['Authorization'] = `Bearer ${token}`;
    return headers;
}

if (endpointLabel) {
    endpointLabel.textContent = endpoint;
}

function setStatus(message, isError = false) {
    statusEl.textContent = message;
    statusEl.dataset.state = isError ? "error" : "success";
}

function resetFormState() {
    editingProductId = null;
    form.reset();
    form.elements.product_id.value = "";
    formTitle.textContent = "Add Product";
    formSubtitle.textContent = "Form fill pannunga, table auto refresh aagum.";
    submitButton.textContent = "Save Product";
    cancelButton.hidden = true;
}

function enterEditMode(product) {
    editingProductId = product._id;
    form.elements.product_id.value = product._id;
    form.elements.name.value = product.name;
    form.elements.category.value = product.category;
    form.elements.expiryDate.value = product.expiryDate;
    form.elements.stockQuantity.value = product.stockQuantity;
    form.elements.price.value = product.price;
    form.elements.description.value = product.description || "";
    form.elements.product_image_url.value = product.productImageUrl;
    formTitle.textContent = "Edit Product";
    formSubtitle.textContent = "Changes save pannina QR code image URL base panna regenerate aagum.";
    submitButton.textContent = "Update Product";
    cancelButton.hidden = false;
    setStatus(`Editing ${product.name}`);
    form.scrollIntoView({ behavior: "smooth", block: "start" });
}

function currency(value) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "USD",
    }).format(value);
}

function getImageUrl(imageUrl) {
    // All products should have images now, but fallback just in case
    if (!imageUrl || imageUrl.trim() === '') {
        return 'https://via.placeholder.com/300?text=No+Image+Available';
    }
    return imageUrl;
}

function renderProducts(products) {
    productsById = Object.fromEntries(products.map((product) => [product._id, product]));

    if (!products.length) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="8" class="empty-state">No products yet. Add your first item.</td>
            </tr>
        `;
        return;
    }

    tableBody.innerHTML = products.map((product) => `
        <tr data-product-id="${product._id}">
            <td>
                <strong>${product.name}</strong>
                <div class="subtle">${product.productId}</div>
            </td>
            <td>${product.category}</td>
            <td>${product.expiryDate}</td>
            <td>${product.stockQuantity}</td>
            <td>${currency(product.price)}</td>
            <td><img class="product-thumb" src="${getImageUrl(product.productImageUrl)}" alt="${product.name}"></td>
            <td><img class="qr-thumb" src="${product.qrCode}" alt="QR for ${product.name}"></td>
            <td>
                <div class="action-row">
                    <button type="button" class="table-button edit-button" data-action="edit" data-id="${product._id}">Edit</button>
                    <button type="button" class="table-button delete-button" data-action="delete" data-id="${product._id}" data-name="${product.name}">Delete</button>
                </div>
            </td>
        </tr>
    `).join("");
}

async function loadProducts() {
    try {
        const response = await fetch(endpoint, { headers: getAuthHeaders() });
        const data = await response.json();
        renderProducts(data.products || []);
    } catch (error) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="8" class="empty-state">Unable to load products right now.</td>
            </tr>
        `;
    }
}

function renderUsers(users) {
    if (!users || !users.length) {
        usersBody.innerHTML = `
            <tr>
                <td colspan="5" class="empty-state">No users yet.</td>
            </tr>
        `;
        return;
    }

    usersBody.innerHTML = users.map((u) => `
        <tr>
            <td>${u.name}</td>
            <td>${u.email}</td>
            <td>${u.phone || ''}</td>
            <td>${u.role}</td>
            <td>${u.organization || ''}</td>
        </tr>
    `).join('');
}

async function loadUsers() {
    try {
        const res = await fetch(usersEndpoint, { headers: getAuthHeaders() });
        const data = await res.json();
        renderUsers(data.users || []);
    } catch (err) {
        usersBody.innerHTML = `
            <tr>
                <td colspan="5" class="empty-state">Unable to load users right now.</td>
            </tr>
        `;
    }
}

async function deleteProduct(productId, productName) {
    const confirmed = window.confirm(`Delete ${productName}?`);
    if (!confirmed) {
        return;
    }

    setStatus(`Deleting ${productName}...`);

    try {
        const response = await fetch(`${endpoint}/${productId}`, {
            method: "DELETE",
            headers: getAuthHeaders(),
        });
        const data = await response.json();

        if (!response.ok) {
            setStatus(data.message || "Unable to delete product.", true);
            return;
        }

        if (editingProductId === productId) {
            resetFormState();
        }

        setStatus("Product deleted successfully.");
        await loadProducts();
    } catch (error) {
        setStatus("Delete request failed. Please try again.", true);
    }
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const formData = new FormData(form);
    const payload = {
        name: formData.get("name"),
        category: formData.get("category"),
        expiryDate: formData.get("expiryDate"),
        stockQuantity: Number(formData.get("stockQuantity")),
        price: formData.get("price"),
        description: formData.get("description"),
        product_image_url: formData.get("product_image_url"),
    };

    const isEditing = Boolean(editingProductId);
    const requestUrl = isEditing ? `${endpoint}/${editingProductId}` : endpoint;
    const requestMethod = isEditing ? "PUT" : "POST";

    setStatus(isEditing ? "Updating product..." : "Saving product...");

    try {
        const response = await fetch(requestUrl, {
            method: requestMethod,
            headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify(payload),
        });

        const data = await response.json();

        if (!response.ok) {
            const message = data.errors
                ? JSON.stringify(data.errors)
                : data.message || "Unable to save product.";
            setStatus(message, true);
            return;
        }

        resetFormState();
        setStatus(
            isEditing
                ? "Product updated. QR code regenerated automatically."
                : "Product saved. QR code generated automatically."
        );
        await loadProducts();
    } catch (error) {
        setStatus("Request failed. Please try again.", true);
    }
});

tableBody.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) {
        return;
    }

    const action = button.dataset.action;

    if (action === "edit") {
        enterEditMode(productsById[button.dataset.id]);
        return;
    }

    if (action === "delete") {
        await deleteProduct(button.dataset.id, button.dataset.name);
    }
});

cancelButton.addEventListener("click", () => {
    resetFormState();
    setStatus("Edit cancelled.");
});

resetFormState();
loadProducts();
loadUsers();
