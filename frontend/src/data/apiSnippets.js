// ─────────────────────────────────────────────────────────────────────────────
// strapQ public API — code samples for the developer docs.
// Every group exports { node, python, csharp, java }. A value is either a code
// string or { code, label } (label = framework shown in the tab header).
//
// Conventions: Node 18+ (global fetch), Python 3.9+ (requests),
// C# .NET 8 (HttpClient + System.Net.Http.Json), Java 17 (java.net.http + Jackson).
// Node samples deliberately avoid JS template literals so nothing needs escaping here.
// ─────────────────────────────────────────────────────────────────────────────

// ═════════════════════════════ QUICKSTART ═════════════════════════════

export const FIRST_CALL = {
    node: `const res = await fetch('https://api.strapq.com/v1/shipments', {
  headers: { 'X-API-Key': process.env.STRAPQ_API_KEY },
});

console.log(res.status, await res.json());
// 200 { ok: true, data: [], meta: { total: 0, page: 1, per_page: 20 } }`,
    python: `import os
import requests

res = requests.get(
    'https://api.strapq.com/v1/shipments',
    headers={'X-API-Key': os.environ['STRAPQ_API_KEY']},
)

print(res.status_code, res.json())
# 200 {'ok': True, 'data': [], 'meta': {'total': 0, 'page': 1, 'per_page': 20}}`,
    csharp: `using var http = new HttpClient();
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var res = await http.GetAsync("https://api.strapq.com/v1/shipments");
Console.WriteLine($"{(int)res.StatusCode} {await res.Content.ReadAsStringAsync()}");
// 200 {"ok":true,"data":[],"meta":{"total":0,"page":1,"per_page":20}}`,
    java: `import java.net.URI;
import java.net.http.*;

var http = HttpClient.newHttpClient();
var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/shipments"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .GET()
    .build();

var res = http.send(req, HttpResponse.BodyHandlers.ofString());
System.out.println(res.statusCode() + " " + res.body());
// 200 {"ok":true,"data":[],"meta":{"total":0,"page":1,"per_page":20}}`,
};

export const CREATE_SHIPMENT = {
    node: `const res = await fetch('https://api.strapq.com/v1/shipments', {
  method: 'POST',
  headers: {
    'X-API-Key': process.env.STRAPQ_API_KEY,
    'Content-Type': 'application/json',
    'X-Idempotency-Key': 'order-12345',   // Prevents duplicate shipments on retry
  },
  body: JSON.stringify({
    type: 'delivery',
    pickup: { city: 'Lagos', address: '12 Broad St, Lagos Island', contact_phone: '+2348012345678' },
    delivery: {
      city: 'Ibadan',
      address: '8 Ring Road',
      contact_name: 'Mrs Okafor',
      contact_phone: '+2348098765432',
    },
    items: [{ name: 'Electronics', quantity: 2, weight_kg: 3.5 }],
    urgency: 'instant',
    metadata: { your_order_id: 'ORD-12345' },
  }),
});

const { data } = await res.json();
console.log(data.tracking_code);  // "STQ8FA2C1E9"
console.log(data.status);         // "matched"`,
    python: `import os
import requests

res = requests.post(
    'https://api.strapq.com/v1/shipments',
    headers={
        'X-API-Key': os.environ['STRAPQ_API_KEY'],
        'X-Idempotency-Key': 'order-12345',  # Prevents duplicate shipments on retry
    },
    json={
        'type': 'delivery',
        'pickup': {'city': 'Lagos', 'address': '12 Broad St, Lagos Island', 'contact_phone': '+2348012345678'},
        'delivery': {
            'city': 'Ibadan',
            'address': '8 Ring Road',
            'contact_name': 'Mrs Okafor',
            'contact_phone': '+2348098765432',
        },
        'items': [{'name': 'Electronics', 'quantity': 2, 'weight_kg': 3.5}],
        'urgency': 'instant',
        'metadata': {'your_order_id': 'ORD-12345'},
    },
)
res.raise_for_status()

data = res.json()['data']
print(data['tracking_code'])  # "STQ8FA2C1E9"
print(data['status'])         # "matched"`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var req = new HttpRequestMessage(HttpMethod.Post, "/v1/shipments")
{
    Content = JsonContent.Create(new
    {
        type = "delivery",
        pickup = new { city = "Lagos", address = "12 Broad St, Lagos Island", contact_phone = "+2348012345678" },
        delivery = new
        {
            city = "Ibadan",
            address = "8 Ring Road",
            contact_name = "Mrs Okafor",
            contact_phone = "+2348098765432",
        },
        items = new[] { new { name = "Electronics", quantity = 2, weight_kg = 3.5 } },
        urgency = "instant",
        metadata = new { your_order_id = "ORD-12345" },
    }),
};
req.Headers.Add("X-Idempotency-Key", "order-12345");  // Prevents duplicate shipments on retry

var res = await http.SendAsync(req);
res.EnsureSuccessStatusCode();

var data = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
Console.WriteLine(data.GetProperty("tracking_code").GetString());  // "STQ8FA2C1E9"
Console.WriteLine(data.GetProperty("status").GetString());         // "matched"`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var body = """
    {
      "type": "delivery",
      "pickup": { "city": "Lagos", "address": "12 Broad St, Lagos Island", "contact_phone": "+2348012345678" },
      "delivery": {
        "city": "Ibadan",
        "address": "8 Ring Road",
        "contact_name": "Mrs Okafor",
        "contact_phone": "+2348098765432"
      },
      "items": [{ "name": "Electronics", "quantity": 2, "weight_kg": 3.5 }],
      "urgency": "instant",
      "metadata": { "your_order_id": "ORD-12345" }
    }
    """;

var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/shipments"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .header("Content-Type", "application/json")
    .header("X-Idempotency-Key", "order-12345")   // Prevents duplicate shipments on retry
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

var res = HttpClient.newHttpClient().send(req, HttpResponse.BodyHandlers.ofString());
var data = new ObjectMapper().readTree(res.body()).path("data");

System.out.println(data.path("tracking_code").asText());  // "STQ8FA2C1E9"
System.out.println(data.path("status").asText());         // "matched"`,
};

export const TRACK_SHIPMENT = {
    node: `const tracking = await fetch('https://api.strapq.com/v1/tracking/STQ8FA2C1E9', {
  headers: { 'X-API-Key': process.env.STRAPQ_API_KEY },
}).then(r => r.json());

console.log(tracking.data.status);               // "in_transit"
console.log(tracking.data.driver.name);          // "Musa A."
console.log(tracking.data.eta_minutes);          // 22
console.log(tracking.data.current_location.lat); // 6.5244`,
    python: `import os
import requests

tracking = requests.get(
    'https://api.strapq.com/v1/tracking/STQ8FA2C1E9',
    headers={'X-API-Key': os.environ['STRAPQ_API_KEY']},
).json()['data']

print(tracking['status'])                   # "in_transit"
print(tracking['driver']['name'])           # "Musa A."
print(tracking['eta_minutes'])              # 22
print(tracking['current_location']['lat'])  # 6.5244`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient();
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var json = await http.GetFromJsonAsync<JsonElement>("https://api.strapq.com/v1/tracking/STQ8FA2C1E9");
var t = json.GetProperty("data");

Console.WriteLine(t.GetProperty("status").GetString());                              // "in_transit"
Console.WriteLine(t.GetProperty("driver").GetProperty("name").GetString());          // "Musa A."
Console.WriteLine(t.GetProperty("eta_minutes").GetInt32());                          // 22
Console.WriteLine(t.GetProperty("current_location").GetProperty("lat").GetDouble()); // 6.5244`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/tracking/STQ8FA2C1E9"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .build();

var res = HttpClient.newHttpClient().send(req, HttpResponse.BodyHandlers.ofString());
var t = new ObjectMapper().readTree(res.body()).path("data");

System.out.println(t.path("status").asText());                          // "in_transit"
System.out.println(t.path("driver").path("name").asText());             // "Musa A."
System.out.println(t.path("eta_minutes").asInt());                      // 22
System.out.println(t.path("current_location").path("lat").asDouble());  // 6.5244`,
};

export const SUBSCRIBE_WEBHOOKS = {
    node: `const res = await fetch('https://api.strapq.com/v1/webhooks', {
  method: 'POST',
  headers: {
    'X-API-Key': process.env.STRAPQ_API_KEY,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    url: 'https://yourapp.com/webhooks/strapq',
    events: ['shipment.created', 'shipment.matched', 'shipment.in_transit',
             'shipment.delivered', 'shipment.cancelled'],
    description: 'Production webhook',
  }),
});

const { data } = await res.json();
// Save the signing secret — it is only shown once
console.log(data.id, data.secret);  // "wh_abc123" "whsec_a1b2c3d4..."`,
    python: `import os
import requests

res = requests.post(
    'https://api.strapq.com/v1/webhooks',
    headers={'X-API-Key': os.environ['STRAPQ_API_KEY']},
    json={
        'url': 'https://yourapp.com/webhooks/strapq',
        'events': ['shipment.created', 'shipment.matched', 'shipment.in_transit',
                   'shipment.delivered', 'shipment.cancelled'],
        'description': 'Production webhook',
    },
)
data = res.json()['data']
# Save the signing secret — it is only shown once
print(data['id'], data['secret'])  # wh_abc123 whsec_a1b2c3d4...`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient();
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var res = await http.PostAsJsonAsync("https://api.strapq.com/v1/webhooks", new
{
    url = "https://yourapp.com/webhooks/strapq",
    events = new[] { "shipment.created", "shipment.matched", "shipment.in_transit",
                     "shipment.delivered", "shipment.cancelled" },
    description = "Production webhook",
});

var data = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
// Save the signing secret — it is only shown once
Console.WriteLine($"{data.GetProperty("id")} {data.GetProperty("secret")}");`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var body = """
    {
      "url": "https://yourapp.com/webhooks/strapq",
      "events": ["shipment.created", "shipment.matched", "shipment.in_transit",
                 "shipment.delivered", "shipment.cancelled"],
      "description": "Production webhook"
    }
    """;

var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/webhooks"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .header("Content-Type", "application/json")
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

var res = HttpClient.newHttpClient().send(req, HttpResponse.BodyHandlers.ofString());
var data = new ObjectMapper().readTree(res.body()).path("data");
// Save the signing secret — it is only shown once
System.out.println(data.path("id").asText() + " " + data.path("secret").asText());`,
};

// ═════════════════════════════ API REFERENCE ═════════════════════════════

export const LIST_SHIPMENTS = {
    node: `const params = new URLSearchParams({ status: 'in_transit', page: '1', per_page: '20' });
const res = await fetch('https://api.strapq.com/v1/shipments?' + params, {
  headers: { 'X-API-Key': process.env.STRAPQ_API_KEY },
});
const { data, meta } = await res.json();
data.forEach(s => console.log(s.tracking_code, s.status));
console.log('total:', meta.total);

// Cancel one (only before it is in transit)
await fetch('https://api.strapq.com/v1/shipments/' + data[0].id + '/cancel', {
  method: 'POST',
  headers: { 'X-API-Key': process.env.STRAPQ_API_KEY },
});`,
    python: `import os
import requests

HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}

res = requests.get(
    'https://api.strapq.com/v1/shipments',
    headers=HEADERS,
    params={'status': 'in_transit', 'page': 1, 'per_page': 20},
).json()
for s in res['data']:
    print(s['tracking_code'], s['status'])
print('total:', res['meta']['total'])

# Cancel one (only before it is in transit)
requests.post(f"https://api.strapq.com/v1/shipments/{res['data'][0]['id']}/cancel", headers=HEADERS)`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var json = await http.GetFromJsonAsync<JsonElement>("/v1/shipments?status=in_transit&page=1&per_page=20");
foreach (var s in json.GetProperty("data").EnumerateArray())
    Console.WriteLine($"{s.GetProperty("tracking_code")} {s.GetProperty("status")}");
Console.WriteLine($"total: {json.GetProperty("meta").GetProperty("total")}");

// Cancel one (only before it is in transit)
var firstId = json.GetProperty("data")[0].GetProperty("id").GetString();
await http.PostAsync($"/v1/shipments/{firstId}/cancel", null);`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var http = HttpClient.newHttpClient();
var key = System.getenv("STRAPQ_API_KEY");

var req = HttpRequest.newBuilder(URI.create(
        "https://api.strapq.com/v1/shipments?status=in_transit&page=1&per_page=20"))
    .header("X-API-Key", key).build();
var json = new ObjectMapper().readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body());

json.path("data").forEach(s ->
    System.out.println(s.path("tracking_code").asText() + " " + s.path("status").asText()));
System.out.println("total: " + json.path("meta").path("total").asInt());

// Cancel one (only before it is in transit)
var firstId = json.path("data").get(0).path("id").asText();
http.send(HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/shipments/" + firstId + "/cancel"))
    .header("X-API-Key", key).POST(HttpRequest.BodyPublishers.noBody()).build(),
    HttpResponse.BodyHandlers.discarding());`,
};

export const DELIVERY_RATES = {
    node: `const res = await fetch('https://api.strapq.com/v1/rates/delivery', {
  method: 'POST',
  headers: {
    'X-API-Key': process.env.STRAPQ_API_KEY,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    pickup_city: 'Lagos',
    delivery_city: 'Ibadan',
    items: [{ quantity: 2, weight_kg: 3.5 }],
  }),
});

const { data } = await res.json();
data.quotes.forEach(q => console.log(q.carrier_name, q.price, q.currency));
console.log('recommended:', data.recommended);`,
    python: `import os
import requests

data = requests.post(
    'https://api.strapq.com/v1/rates/delivery',
    headers={'X-API-Key': os.environ['STRAPQ_API_KEY']},
    json={
        'pickup_city': 'Lagos',
        'delivery_city': 'Ibadan',
        'items': [{'quantity': 2, 'weight_kg': 3.5}],
    },
).json()['data']

for q in data['quotes']:
    print(q['carrier_name'], q['price'], q['currency'])
print('recommended:', data['recommended'])`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient();
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var res = await http.PostAsJsonAsync("https://api.strapq.com/v1/rates/delivery", new
{
    pickup_city = "Lagos",
    delivery_city = "Ibadan",
    items = new[] { new { quantity = 2, weight_kg = 3.5 } },
});

var data = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
foreach (var q in data.GetProperty("quotes").EnumerateArray())
    Console.WriteLine($"{q.GetProperty("carrier_name")} {q.GetProperty("price")} {q.GetProperty("currency")}");
Console.WriteLine($"recommended: {data.GetProperty("recommended")}");`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var body = """
    { "pickup_city": "Lagos", "delivery_city": "Ibadan",
      "items": [{ "quantity": 2, "weight_kg": 3.5 }] }
    """;

var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/rates/delivery"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .header("Content-Type", "application/json")
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

var res = HttpClient.newHttpClient().send(req, HttpResponse.BodyHandlers.ofString());
var data = new ObjectMapper().readTree(res.body()).path("data");

data.path("quotes").forEach(q -> System.out.println(
    q.path("carrier_name").asText() + " " + q.path("price").asInt() + " " + q.path("currency").asText()));
System.out.println("recommended: " + data.path("recommended").asText());`,
};

export const STORAGE_BOOKING = {
    node: `const BASE = 'https://api.strapq.com';
const headers = { 'X-API-Key': process.env.STRAPQ_API_KEY, 'Content-Type': 'application/json' };

// Browse cold stores in Lagos with at least 5 free slots
const params = new URLSearchParams({ city: 'Lagos', type: 'cold_storage', min_slots: '5' });
const facilities = await fetch(BASE + '/v1/storage/facilities?' + params, { headers })
  .then(r => r.json());

// Book 10 slots for 30 days
const booking = await fetch(BASE + '/v1/storage/bookings', {
  method: 'POST',
  headers,
  body: JSON.stringify({
    facility_id: facilities.data[0].id,
    slots_needed: 10,
    start_date: '2026-11-01T00:00:00Z',
    duration_days: 30,
    storage_category: 'agricultural',
    perishable_type: 'perishable',
  }),
}).then(r => r.json());

console.log(booking.data.id, booking.data.total_price);`,
    python: `import os
import requests

BASE = 'https://api.strapq.com'
HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}

# Browse cold stores in Lagos with at least 5 free slots
facilities = requests.get(f'{BASE}/v1/storage/facilities', headers=HEADERS,
                          params={'city': 'Lagos', 'type': 'cold_storage', 'min_slots': 5}).json()

# Book 10 slots for 30 days
booking = requests.post(f'{BASE}/v1/storage/bookings', headers=HEADERS, json={
    'facility_id': facilities['data'][0]['id'],
    'slots_needed': 10,
    'start_date': '2026-11-01T00:00:00Z',
    'duration_days': 30,
    'storage_category': 'agricultural',
    'perishable_type': 'perishable',
}).json()

print(booking['data']['id'], booking['data']['total_price'])`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

// Browse cold stores in Lagos with at least 5 free slots
var facilities = await http.GetFromJsonAsync<JsonElement>(
    "/v1/storage/facilities?city=Lagos&type=cold_storage&min_slots=5");
var facilityId = facilities.GetProperty("data")[0].GetProperty("id").GetString();

// Book 10 slots for 30 days
var res = await http.PostAsJsonAsync("/v1/storage/bookings", new
{
    facility_id = facilityId,
    slots_needed = 10,
    start_date = "2026-11-01T00:00:00Z",
    duration_days = 30,
    storage_category = "agricultural",
    perishable_type = "perishable",
});
var booking = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
Console.WriteLine($"{booking.GetProperty("id")} {booking.GetProperty("total_price")}");`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var http = HttpClient.newHttpClient();
var mapper = new ObjectMapper();
var key = System.getenv("STRAPQ_API_KEY");

// Browse cold stores in Lagos with at least 5 free slots
var list = HttpRequest.newBuilder(URI.create(
        "https://api.strapq.com/v1/storage/facilities?city=Lagos&type=cold_storage&min_slots=5"))
    .header("X-API-Key", key).build();
var facilities = mapper.readTree(http.send(list, HttpResponse.BodyHandlers.ofString()).body());
var facilityId = facilities.path("data").get(0).path("id").asText();

// Book 10 slots for 30 days
var body = """
    { "facility_id": "%s", "slots_needed": 10, "start_date": "2026-11-01T00:00:00Z",
      "duration_days": 30, "storage_category": "agricultural", "perishable_type": "perishable" }
    """.formatted(facilityId);
var book = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/storage/bookings"))
    .header("X-API-Key", key).header("Content-Type", "application/json")
    .POST(HttpRequest.BodyPublishers.ofString(body)).build();

var booking = mapper.readTree(http.send(book, HttpResponse.BodyHandlers.ofString()).body()).path("data");
System.out.println(booking.path("id").asText() + " " + booking.path("total_price").asInt());`,
};

export const FLEET_VEHICLE = {
    node: `const res = await fetch('https://api.strapq.com/v1/fleet/vehicles', {
  method: 'POST',
  headers: {
    'X-API-Key': process.env.STRAPQ_API_KEY,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    name: 'Toyota Hilux — AB-123-XY',
    type: 'van',
    plate_number: 'AB-123-XY',
    city: 'Lagos',
    state: 'Lagos',
    total_slots: 50,
  }),
});

const { data: vehicle } = await res.json();
console.log(vehicle.id, vehicle.status);  // "ast_v_abc123" "available"`,
    python: `import os
import requests

vehicle = requests.post(
    'https://api.strapq.com/v1/fleet/vehicles',
    headers={'X-API-Key': os.environ['STRAPQ_API_KEY']},
    json={
        'name': 'Toyota Hilux — AB-123-XY',
        'type': 'van',
        'plate_number': 'AB-123-XY',
        'city': 'Lagos',
        'state': 'Lagos',
        'total_slots': 50,
    },
).json()['data']

print(vehicle['id'], vehicle['status'])  # ast_v_abc123 available`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient();
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var res = await http.PostAsJsonAsync("https://api.strapq.com/v1/fleet/vehicles", new
{
    name = "Toyota Hilux — AB-123-XY",
    type = "van",
    plate_number = "AB-123-XY",
    city = "Lagos",
    state = "Lagos",
    total_slots = 50,
});

var vehicle = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
Console.WriteLine($"{vehicle.GetProperty("id")} {vehicle.GetProperty("status")}");`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var body = """
    { "name": "Toyota Hilux — AB-123-XY", "type": "van", "plate_number": "AB-123-XY",
      "city": "Lagos", "state": "Lagos", "total_slots": 50 }
    """;

var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/fleet/vehicles"))
    .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
    .header("Content-Type", "application/json")
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

var res = HttpClient.newHttpClient().send(req, HttpResponse.BodyHandlers.ofString());
var vehicle = new ObjectMapper().readTree(res.body()).path("data");
System.out.println(vehicle.path("id").asText() + " " + vehicle.path("status").asText());`,
};

export const ACCOUNT_BALANCE = {
    node: `const headers = { 'X-API-Key': process.env.STRAPQ_API_KEY };

const balance = await fetch('https://api.strapq.com/v1/accounts/balance', { headers })
  .then(r => r.json());
console.log('Wallet: NGN', balance.data.wallet_balance);
console.log('Fund via', balance.data.dva.bank_name, balance.data.dva.account_number);

const txns = await fetch('https://api.strapq.com/v1/accounts/transactions?type=debit&per_page=5', { headers })
  .then(r => r.json());
txns.data.forEach(t => console.log(t.created_at, t.amount, t.description));`,
    python: `import os
import requests

HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}

balance = requests.get('https://api.strapq.com/v1/accounts/balance', headers=HEADERS).json()['data']
print(f"Wallet: NGN {balance['wallet_balance']:,.0f}")
print('Fund via', balance['dva']['bank_name'], balance['dva']['account_number'])

txns = requests.get('https://api.strapq.com/v1/accounts/transactions', headers=HEADERS,
                    params={'type': 'debit', 'per_page': 5}).json()['data']
for t in txns:
    print(t['created_at'], t['amount'], t['description'])`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var balance = (await http.GetFromJsonAsync<JsonElement>("/v1/accounts/balance")).GetProperty("data");
var dva = balance.GetProperty("dva");
Console.WriteLine($"Wallet: NGN {balance.GetProperty("wallet_balance")}");
Console.WriteLine($"Fund via {dva.GetProperty("bank_name")} {dva.GetProperty("account_number")}");

var txns = await http.GetFromJsonAsync<JsonElement>("/v1/accounts/transactions?type=debit&per_page=5");
foreach (var t in txns.GetProperty("data").EnumerateArray())
    Console.WriteLine($"{t.GetProperty("created_at")} {t.GetProperty("amount")} {t.GetProperty("description")}");`,
    java: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

var http = HttpClient.newHttpClient();
var mapper = new ObjectMapper();
var key = System.getenv("STRAPQ_API_KEY");

var balReq = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/accounts/balance"))
    .header("X-API-Key", key).build();
var balance = mapper.readTree(http.send(balReq, HttpResponse.BodyHandlers.ofString()).body()).path("data");
System.out.println("Wallet: NGN " + balance.path("wallet_balance").asLong());
System.out.println("Fund via " + balance.path("dva").path("bank_name").asText()
    + " " + balance.path("dva").path("account_number").asText());

var txReq = HttpRequest.newBuilder(URI.create(
        "https://api.strapq.com/v1/accounts/transactions?type=debit&per_page=5"))
    .header("X-API-Key", key).build();
mapper.readTree(http.send(txReq, HttpResponse.BodyHandlers.ofString()).body()).path("data")
    .forEach(t -> System.out.println(t.path("created_at").asText() + " "
        + t.path("amount").asLong() + " " + t.path("description").asText()));`,
};

export const VERIFY_SIGNATURE = {
    node: `const crypto = require('crypto');

function verifyWebhook(rawBody, signature, secret) {
  const expected = 'sha256=' +
    crypto.createHmac('sha256', secret)
      .update(rawBody)          // Use the RAW body, not parsed JSON
      .digest('hex');
  const a = Buffer.from(signature || '');
  const b = Buffer.from(expected);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}`,
    python: `import hashlib
import hmac


def verify_webhook(raw_body: bytes, signature: str, secret: str) -> bool:
    expected = 'sha256=' + hmac.new(
        secret.encode(),
        raw_body,               # Use the raw bytes, not the parsed dict
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature or '', expected)`,
    csharp: `using System.Security.Cryptography;
using System.Text;

static bool VerifyWebhook(byte[] rawBody, string? signature, string secret)
{
    // Use the RAW request body, not a re-serialized object
    var hash = HMACSHA256.HashData(Encoding.UTF8.GetBytes(secret), rawBody);
    var expected = "sha256=" + Convert.ToHexString(hash).ToLowerInvariant();
    return CryptographicOperations.FixedTimeEquals(
        Encoding.UTF8.GetBytes(signature ?? ""),
        Encoding.UTF8.GetBytes(expected));
}`,
    java: `import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

static boolean verifyWebhook(byte[] rawBody, String signature, String secret) throws Exception {
    var mac = Mac.getInstance("HmacSHA256");
    mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
    // Use the RAW request body, not a re-serialized object
    var expected = "sha256=" + HexFormat.of().formatHex(mac.doFinal(rawBody));
    return MessageDigest.isEqual(
        (signature == null ? "" : signature).getBytes(StandardCharsets.UTF_8),
        expected.getBytes(StandardCharsets.UTF_8));
}`,
};

export const AUTH_AND_ERRORS = {
    node: `async function strapq(path, { method = 'GET', body, idempotencyKey } = {}) {
  const res = await fetch('https://api.strapq.com' + path, {
    method,
    headers: {
      'X-API-Key': process.env.STRAPQ_API_KEY,           // required on every call
      'Content-Type': 'application/json',
      ...(idempotencyKey && { 'X-Idempotency-Key': idempotencyKey }),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = await res.json();
  if (!json.ok) {
    // e.g. 403 INSUFFICIENT_SCOPE, 429 RATE_LIMITED
    const err = new Error(json.error.message);
    err.code = json.error.code;
    err.requestId = json.meta?.request_id;
    throw err;
  }
  return json;
}

await strapq('/v1/shipments', { method: 'POST', body: { /* ... */ }, idempotencyKey: 'order-123' });`,
    python: `import os
import requests


class StrapQError(Exception):
    def __init__(self, code, message, request_id=None):
        super().__init__(f'{code}: {message}')
        self.code, self.request_id = code, request_id


def strapq(method: str, path: str, json=None, idempotency_key: str = None):
    headers = {'X-API-Key': os.environ['STRAPQ_API_KEY']}  # required on every call
    if idempotency_key:
        headers['X-Idempotency-Key'] = idempotency_key
    body = requests.request(method, f'https://api.strapq.com{path}', headers=headers, json=json).json()
    if not body['ok']:
        # e.g. 403 INSUFFICIENT_SCOPE, 429 RATE_LIMITED
        err = body['error']
        raise StrapQError(err['code'], err['message'], body.get('meta', {}).get('request_id'))
    return body


strapq('POST', '/v1/shipments', json={...}, idempotency_key='order-123')`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

public class StrapQClient
{
    private readonly HttpClient _http = new() { BaseAddress = new Uri("https://api.strapq.com") };

    public StrapQClient(string apiKey) =>
        _http.DefaultRequestHeaders.Add("X-API-Key", apiKey);   // required on every call

    public async Task<JsonElement> SendAsync(HttpMethod method, string path,
        object? body = null, string? idempotencyKey = null)
    {
        var req = new HttpRequestMessage(method, path);
        if (body is not null) req.Content = JsonContent.Create(body);
        if (idempotencyKey is not null) req.Headers.Add("X-Idempotency-Key", idempotencyKey);

        var res = await _http.SendAsync(req);
        var json = await res.Content.ReadFromJsonAsync<JsonElement>();
        if (!json.GetProperty("ok").GetBoolean())
        {
            // e.g. 403 INSUFFICIENT_SCOPE, 429 RATE_LIMITED
            var err = json.GetProperty("error");
            throw new HttpRequestException(
                $"{err.GetProperty("code")}: {err.GetProperty("message")}", null, res.StatusCode);
        }
        return json;
    }
}`,
    java: `import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

public class StrapQClient {
    private final HttpClient http = HttpClient.newHttpClient();
    private final ObjectMapper mapper = new ObjectMapper();
    private final String apiKey;

    public StrapQClient(String apiKey) { this.apiKey = apiKey; }

    public JsonNode send(String method, String path, String jsonBody, String idempotencyKey) throws Exception {
        var builder = HttpRequest.newBuilder(URI.create("https://api.strapq.com" + path))
            .header("X-API-Key", apiKey)                    // required on every call
            .header("Content-Type", "application/json")
            .method(method, jsonBody == null
                ? HttpRequest.BodyPublishers.noBody()
                : HttpRequest.BodyPublishers.ofString(jsonBody));
        if (idempotencyKey != null) builder.header("X-Idempotency-Key", idempotencyKey);

        var res = http.send(builder.build(), HttpResponse.BodyHandlers.ofString());
        var json = mapper.readTree(res.body());
        if (!json.path("ok").asBoolean()) {
            // e.g. 403 INSUFFICIENT_SCOPE, 429 RATE_LIMITED
            var err = json.path("error");
            throw new RuntimeException(err.path("code").asText() + ": " + err.path("message").asText());
        }
        return json;
    }
}`,
};

// ═════════════════════════════ INTEGRATION GUIDES ═════════════════════════════

export const GUIDE_CHECKOUT = {
    node: `const STRAPQ_KEY = process.env.STRAPQ_API_KEY;
const BASE = 'https://api.strapq.com';

// ─── Step 1: Get rate quotes at checkout ───
async function getDeliveryRates(cart, shippingCity) {
  const res = await fetch(BASE + '/v1/rates/delivery', {
    method: 'POST',
    headers: { 'X-API-Key': STRAPQ_KEY, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      pickup_city: 'Lagos',
      delivery_city: shippingCity,
      items: cart.items.map(i => ({ quantity: i.qty, weight_kg: i.weight })),
    }),
  });
  const { data } = await res.json();
  return data.quotes;   // Show these to the customer
}

// ─── Step 2: Create shipment when the customer pays ───
async function createShipment(order, selectedCarrierId) {
  const res = await fetch(BASE + '/v1/shipments', {
    method: 'POST',
    headers: {
      'X-API-Key': STRAPQ_KEY,
      'Content-Type': 'application/json',
      'X-Idempotency-Key': 'order-' + order.id,   // ← prevents duplicates
    },
    body: JSON.stringify({
      type: 'delivery',
      pickup: { city: 'Lagos', address: '12 Broad St, Lagos Island', contact_phone: '+2348012345678' },
      delivery: {
        city: order.shippingCity,
        address: order.shippingAddress,
        contact_name: order.customerName,
        contact_phone: order.customerPhone,
      },
      items: order.items.map(i => ({ name: i.name, quantity: i.qty, weight_kg: i.weight })),
      urgency: 'instant',
      preferred_partner_id: selectedCarrierId,
      metadata: { order_id: order.id, customer_email: order.email, source: 'website' },
    }),
  });
  const { data } = await res.json();
  return data.tracking_code;  // Send this to the customer
}`,
    python: `import os
import requests

API_KEY = os.environ['STRAPQ_API_KEY']
BASE = 'https://api.strapq.com'
HEADERS = {'X-API-Key': API_KEY}


# ─── Step 1: Get rate quotes at checkout ───
def get_delivery_rates(pickup_city: str, delivery_city: str, items: list) -> list:
    res = requests.post(f'{BASE}/v1/rates/delivery', headers=HEADERS, json={
        'pickup_city': pickup_city,
        'delivery_city': delivery_city,
        'items': [{'quantity': i['qty'], 'weight_kg': i['weight']} for i in items],
    })
    res.raise_for_status()
    return res.json()['data']['quotes']  # Show these to the customer


# ─── Step 2: Create shipment when the customer pays ───
def create_shipment(order: dict, carrier_id: str = None) -> str:
    res = requests.post(f'{BASE}/v1/shipments', headers={
        **HEADERS,
        'X-Idempotency-Key': f"order-{order['id']}",  # ← prevents duplicates
    }, json={
        'type': 'delivery',
        'pickup': {'city': 'Lagos', 'address': '12 Broad St, Lagos Island', 'contact_phone': '+2348012345678'},
        'delivery': {
            'city': order['shipping_city'],
            'address': order['shipping_address'],
            'contact_name': order['customer_name'],
            'contact_phone': order['customer_phone'],
        },
        'items': [{'name': i['name'], 'quantity': i['qty'], 'weight_kg': i['weight']} for i in order['items']],
        'urgency': 'instant',
        'preferred_partner_id': carrier_id,
        'metadata': {'order_id': order['id'], 'source': 'website'},
    })
    res.raise_for_status()
    return res.json()['data']['tracking_code']  # Send to customer


# ─── Usage ───
quotes = get_delivery_rates('Lagos', 'Ibadan', [{'qty': 2, 'weight': 3.5}])
for q in quotes:
    print(f"{q['carrier_name']}: NGN {q['price']}")`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

public record CartItem(string Name, int Qty, double Weight);
public record Order(string Id, string ShippingCity, string ShippingAddress,
                    string CustomerName, string CustomerPhone, List<CartItem> Items);

public class StrapQCheckout
{
    private readonly HttpClient _http = new() { BaseAddress = new Uri("https://api.strapq.com") };

    public StrapQCheckout() =>
        _http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

    // ─── Step 1: Get rate quotes at checkout ───
    public async Task<JsonElement> GetDeliveryRatesAsync(string deliveryCity, List<CartItem> items)
    {
        var res = await _http.PostAsJsonAsync("/v1/rates/delivery", new
        {
            pickup_city = "Lagos",
            delivery_city = deliveryCity,
            items = items.Select(i => new { quantity = i.Qty, weight_kg = i.Weight }),
        });
        res.EnsureSuccessStatusCode();
        var json = await res.Content.ReadFromJsonAsync<JsonElement>();
        return json.GetProperty("data").GetProperty("quotes");   // Show these to the customer
    }

    // ─── Step 2: Create shipment when the customer pays ───
    public async Task<string> CreateShipmentAsync(Order order, string? carrierId)
    {
        var req = new HttpRequestMessage(HttpMethod.Post, "/v1/shipments")
        {
            Content = JsonContent.Create(new
            {
                type = "delivery",
                pickup = new { city = "Lagos", address = "12 Broad St, Lagos Island", contact_phone = "+2348012345678" },
                delivery = new
                {
                    city = order.ShippingCity,
                    address = order.ShippingAddress,
                    contact_name = order.CustomerName,
                    contact_phone = order.CustomerPhone,
                },
                items = order.Items.Select(i => new { name = i.Name, quantity = i.Qty, weight_kg = i.Weight }),
                urgency = "instant",
                preferred_partner_id = carrierId,
                metadata = new { order_id = order.Id, source = "website" },
            }),
        };
        req.Headers.Add("X-Idempotency-Key", $"order-{order.Id}");   // ← prevents duplicates

        var res = await _http.SendAsync(req);
        res.EnsureSuccessStatusCode();
        var json = await res.Content.ReadFromJsonAsync<JsonElement>();
        return json.GetProperty("data").GetProperty("tracking_code").GetString()!;  // Send to customer
    }
}`,
    java: `import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;
import java.util.*;

public class StrapQCheckout {
    private static final String BASE = "https://api.strapq.com";
    private final HttpClient http = HttpClient.newHttpClient();
    private final ObjectMapper mapper = new ObjectMapper();
    private final String apiKey = System.getenv("STRAPQ_API_KEY");

    private JsonNode post(String path, Object body, String idempotencyKey) throws Exception {
        var builder = HttpRequest.newBuilder(URI.create(BASE + path))
            .header("X-API-Key", apiKey)
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body)));
        if (idempotencyKey != null) builder.header("X-Idempotency-Key", idempotencyKey);
        var res = http.send(builder.build(), HttpResponse.BodyHandlers.ofString());
        return mapper.readTree(res.body());
    }

    // ─── Step 1: Get rate quotes at checkout ───
    public JsonNode getDeliveryRates(String deliveryCity, List<Map<String, Object>> items) throws Exception {
        var body = Map.of("pickup_city", "Lagos", "delivery_city", deliveryCity, "items", items);
        return post("/v1/rates/delivery", body, null).path("data").path("quotes");  // Show to the customer
    }

    // ─── Step 2: Create shipment when the customer pays ───
    public String createShipment(Map<String, Object> order, String carrierId) throws Exception {
        var body = new LinkedHashMap<String, Object>();
        body.put("type", "delivery");
        body.put("pickup", Map.of("city", "Lagos", "address", "12 Broad St, Lagos Island",
                                  "contact_phone", "+2348012345678"));
        body.put("delivery", Map.of(
            "city", order.get("shipping_city"),
            "address", order.get("shipping_address"),
            "contact_name", order.get("customer_name"),
            "contact_phone", order.get("customer_phone")));
        body.put("items", order.get("items"));
        body.put("urgency", "instant");
        body.put("preferred_partner_id", carrierId);
        body.put("metadata", Map.of("order_id", order.get("id"), "source", "website"));

        var json = post("/v1/shipments", body, "order-" + order.get("id"));  // ← prevents duplicates
        return json.path("data").path("tracking_code").asText();            // Send to customer
    }
}`,
};

export const GUIDE_WEBHOOKS = {
    node: {
        label: 'Express',
        code: `const crypto = require('crypto');
const express = require('express');
const app = express();

const WEBHOOK_SECRET = process.env.STRAPQ_WEBHOOK_SECRET;

function isValidSignature(rawBody, signature) {
  const expected = 'sha256=' + crypto.createHmac('sha256', WEBHOOK_SECRET).update(rawBody).digest('hex');
  const a = Buffer.from(signature || '');
  const b = Buffer.from(expected);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

// IMPORTANT: express.raw() keeps the raw body for signature verification
app.post('/webhooks/strapq', express.raw({ type: 'application/json' }), (req, res) => {
  // ─── 1. Verify signature ───
  if (!isValidSignature(req.body, req.headers['x-strapq-signature'])) {
    return res.status(401).send('Invalid signature');
  }

  // ─── 2. Parse and handle events ───
  const { event, data } = JSON.parse(req.body);
  switch (event) {
    case 'shipment.in_transit':
      sendSMS(data.metadata?.customer_phone,
        'Your order is on the way! Track: strapq.com/track/' + data.tracking_code);
      break;
    case 'shipment.delivered':
      updateOrder(data.metadata?.order_id, { status: 'delivered' });
      break;
    case 'shipment.cancelled':
      updateOrder(data.metadata?.order_id, { status: 'cancelled' });
      break;
    case 'iot.alert':
      alertOpsTeam('Temperature ' + data.temperature_c + '°C at ' + data.facility);
      break;
  }

  // ─── 3. Always return 200 quickly ───
  res.sendStatus(200);
});

app.listen(3000);`,
    },
    python: {
        label: 'Flask',
        code: `import hashlib
import hmac
import os

from flask import Flask, abort, request

app = Flask(__name__)
WEBHOOK_SECRET = os.environ['STRAPQ_WEBHOOK_SECRET']


def is_valid_signature(raw_body: bytes, signature: str) -> bool:
    expected = 'sha256=' + hmac.new(WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature or '', expected)


@app.route('/webhooks/strapq', methods=['POST'])
def handle_webhook():
    # ─── 1. Verify signature (request.data = raw bytes) ───
    if not is_valid_signature(request.data, request.headers.get('X-StrapQ-Signature', '')):
        abort(401, 'Invalid signature')

    # ─── 2. Parse and handle events ───
    payload = request.get_json()
    event, data = payload['event'], payload['data']

    if event == 'shipment.in_transit':
        send_sms(data['metadata']['customer_phone'],
                 f"Your order is on the way! Track: strapq.com/track/{data['tracking_code']}")
    elif event == 'shipment.delivered':
        update_order(data['metadata']['order_id'], status='delivered')
    elif event == 'shipment.cancelled':
        update_order(data['metadata']['order_id'], status='cancelled')
    elif event == 'iot.alert':
        alert_ops_team(f"Temperature {data['temperature_c']}°C at {data['facility']}")

    # ─── 3. Always return 200 quickly ───
    return 'OK', 200`,
    },
    csharp: {
        label: 'ASP.NET Core',
        code: `using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();
var secret = Environment.GetEnvironmentVariable("STRAPQ_WEBHOOK_SECRET")!;

app.MapPost("/webhooks/strapq", async (HttpRequest request) =>
{
    // ─── 1. Read the RAW body and verify the signature ───
    using var ms = new MemoryStream();
    await request.Body.CopyToAsync(ms);
    var raw = ms.ToArray();

    var expected = "sha256=" + Convert.ToHexString(
        HMACSHA256.HashData(Encoding.UTF8.GetBytes(secret), raw)).ToLowerInvariant();
    var signature = request.Headers["X-StrapQ-Signature"].ToString();

    if (!CryptographicOperations.FixedTimeEquals(
            Encoding.UTF8.GetBytes(signature), Encoding.UTF8.GetBytes(expected)))
        return Results.Unauthorized();

    // ─── 2. Parse and handle events ───
    using var doc = JsonDocument.Parse(raw);
    var evt = doc.RootElement.GetProperty("event").GetString();
    var data = doc.RootElement.GetProperty("data");

    switch (evt)
    {
        case "shipment.in_transit":
            Console.WriteLine($"On the way: strapq.com/track/{data.GetProperty("tracking_code")}");
            break;
        case "shipment.delivered":
            // await orders.MarkDeliveredAsync(data.GetProperty("metadata").GetProperty("order_id").GetString());
            break;
        case "shipment.cancelled":
            // await orders.MarkCancelledAsync(...);
            break;
        case "iot.alert":
            Console.WriteLine($"Temperature {data.GetProperty("temperature_c")}°C at {data.GetProperty("facility")}");
            break;
    }

    // ─── 3. Always return 200 quickly ───
    return Results.Ok();
});

app.Run();`,
    },
    java: {
        label: 'Spring Boot',
        code: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
public class StrapQWebhookController {
    private final String secret = System.getenv("STRAPQ_WEBHOOK_SECRET");
    private final ObjectMapper mapper = new ObjectMapper();

    // byte[] @RequestBody keeps the RAW body for signature verification
    @PostMapping("/webhooks/strapq")
    public ResponseEntity<String> handle(
            @RequestBody byte[] raw,
            @RequestHeader(value = "X-StrapQ-Signature", defaultValue = "") String signature) throws Exception {

        // ─── 1. Verify signature ───
        var mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        var expected = "sha256=" + HexFormat.of().formatHex(mac.doFinal(raw));
        if (!MessageDigest.isEqual(signature.getBytes(StandardCharsets.UTF_8),
                                   expected.getBytes(StandardCharsets.UTF_8))) {
            return ResponseEntity.status(401).body("Invalid signature");
        }

        // ─── 2. Parse and handle events ───
        var payload = mapper.readTree(raw);
        var data = payload.path("data");
        switch (payload.path("event").asText()) {
            case "shipment.in_transit" -> System.out.println(
                "On the way: strapq.com/track/" + data.path("tracking_code").asText());
            case "shipment.delivered" -> { /* orderService.markDelivered(data.path("metadata").path("order_id").asText()); */ }
            case "shipment.cancelled" -> { /* orderService.markCancelled(...); */ }
            case "iot.alert" -> System.out.println(
                "Temperature " + data.path("temperature_c").asDouble() + "°C at " + data.path("facility").asText());
            default -> { }
        }

        // ─── 3. Always return 200 quickly ───
        return ResponseEntity.ok("OK");
    }
}`,
    },
};

export const GUIDE_TRACKING = {
    node: {
        label: 'React widget',
        code: `import { useEffect, useState } from 'react';

// Tip: call strapQ from your own backend and proxy the result —
// never ship a live API key to the browser.
export function TrackingWidget({ trackingCode }) {
  const [tracking, setTracking] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let stopped = false;
    const load = async () => {
      try {
        const json = await fetch('/api/tracking/' + trackingCode).then(r => r.json());
        if (stopped) return;
        if (json.ok) setTracking(json.data);
        else setError(json.error.message);
      } catch {
        if (!stopped) setError('Failed to fetch tracking');
      }
    };
    load();
    const interval = setInterval(load, 30000);   // Poll every 30s while in transit
    return () => { stopped = true; clearInterval(interval); };
  }, [trackingCode]);

  if (error) return <div className="text-red-500">{error}</div>;
  if (!tracking) return <div>Loading…</div>;

  return (
    <div className="tracking-widget p-4 border rounded-lg">
      <h3 className="font-bold">Order {tracking.tracking_code}</h3>
      <p>Status: <strong>{tracking.status_label}</strong></p>
      {tracking.eta_minutes != null && <p>ETA: {tracking.eta_minutes} minutes</p>}
      {tracking.driver && <p>Driver: {tracking.driver.name} — {tracking.driver.vehicle}</p>}
    </div>
  );
}`,
    },
    python: {
        label: 'Polling worker',
        code: `import os
import time

import requests

HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}
FINAL_STATES = {'delivered', 'cancelled'}


def watch(tracking_code: str, every_seconds: int = 30):
    """Poll a shipment until it is delivered or cancelled (prefer webhooks in production)."""
    last_status = None
    while True:
        t = requests.get(f'https://api.strapq.com/v1/tracking/{tracking_code}', headers=HEADERS).json()['data']
        if t['status'] != last_status:
            last_status = t['status']
            driver = (t.get('driver') or {}).get('name', '—')
            print(f"{tracking_code}: {t['status_label']} · driver {driver} · ETA {t.get('eta_minutes')} min")
        if t['status'] in FINAL_STATES:
            return t
        time.sleep(every_seconds)


watch('STQ8FA2C1E9')`,
    },
    csharp: {
        label: 'Polling worker',
        code: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

var finalStates = new HashSet<string> { "delivered", "cancelled" };
string? lastStatus = null;
using var timer = new PeriodicTimer(TimeSpan.FromSeconds(30));  // prefer webhooks in production

do
{
    var json = await http.GetFromJsonAsync<JsonElement>("/v1/tracking/STQ8FA2C1E9");
    var t = json.GetProperty("data");
    var status = t.GetProperty("status").GetString()!;

    if (status != lastStatus)
    {
        lastStatus = status;
        var driver = t.TryGetProperty("driver", out var d) && d.ValueKind == JsonValueKind.Object
            ? d.GetProperty("name").GetString() : "—";
        Console.WriteLine($"{t.GetProperty("status_label")} · driver {driver} · ETA {t.GetProperty("eta_minutes")} min");
    }
    if (finalStates.Contains(status)) break;
} while (await timer.WaitForNextTickAsync());`,
    },
    java: {
        label: 'Polling worker',
        code: `import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;
import java.util.Set;

public class TrackingWatcher {
    public static void main(String[] args) throws Exception {
        var http = HttpClient.newHttpClient();
        var mapper = new ObjectMapper();
        var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/tracking/STQ8FA2C1E9"))
            .header("X-API-Key", System.getenv("STRAPQ_API_KEY"))
            .build();

        String lastStatus = null;
        while (true) {   // prefer webhooks in production
            var t = mapper.readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body()).path("data");
            var status = t.path("status").asText();
            if (!status.equals(lastStatus)) {
                lastStatus = status;
                System.out.println(t.path("status_label").asText()
                    + " · driver " + t.path("driver").path("name").asText("—")
                    + " · ETA " + t.path("eta_minutes").asText() + " min");
            }
            if (Set.of("delivered", "cancelled").contains(status)) break;
            Thread.sleep(30_000);
        }
    }
}`,
    },
};

export const GUIDE_STORAGE = {
    node: `const STRAPQ_KEY = process.env.STRAPQ_API_KEY;
const BASE = 'https://api.strapq.com';
const headers = { 'X-API-Key': STRAPQ_KEY, 'Content-Type': 'application/json' };

// ─── Step 1: Browse available warehouses ───
const params = new URLSearchParams({ city: 'Lagos', type: 'warehouse', min_slots: '10' });
const facilities = await fetch(BASE + '/v1/storage/facilities?' + params, { headers }).then(r => r.json());

console.log('Found ' + facilities.meta.total + ' warehouses');
facilities.data.forEach(f =>
  console.log('  ' + f.name + ' — ' + f.available_slots + ' slots @ NGN ' + f.price_per_slot + '/slot'));

// ─── Step 2: Book 10 slots for 30 days ───
const booking = await fetch(BASE + '/v1/storage/bookings', {
  method: 'POST',
  headers,
  body: JSON.stringify({
    facility_id: facilities.data[0].id,
    slots_needed: 10,
    start_date: '2026-11-01T00:00:00Z',
    duration_days: 30,
    storage_category: 'agricultural',
    perishable_type: 'non_perishable',
  }),
}).then(r => r.json());
console.log('Booked! ID: ' + booking.data.id + ' · Total: NGN ' + booking.data.total_price);

// ─── Step 3: List your active bookings ───
const mine = await fetch(BASE + '/v1/storage/bookings?status=active', { headers }).then(r => r.json());
console.log('Active bookings: ' + mine.meta.total);`,
    python: `import os
import requests

BASE = 'https://api.strapq.com'
HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}

# ─── Step 1: Browse available warehouses ───
facilities = requests.get(f'{BASE}/v1/storage/facilities', headers=HEADERS,
                          params={'city': 'Lagos', 'type': 'warehouse', 'min_slots': 10}).json()

print(f"Found {facilities['meta']['total']} warehouses")
for f in facilities['data']:
    print(f"  {f['name']} — {f['available_slots']} slots @ NGN {f['price_per_slot']}/slot")

# ─── Step 2: Book 10 slots for 30 days ───
booking = requests.post(f'{BASE}/v1/storage/bookings', headers=HEADERS, json={
    'facility_id': facilities['data'][0]['id'],
    'slots_needed': 10,
    'start_date': '2026-11-01T00:00:00Z',
    'duration_days': 30,
    'storage_category': 'agricultural',
    'perishable_type': 'non_perishable',
}).json()
print(f"Booked! ID: {booking['data']['id']} · Total: NGN {booking['data']['total_price']:,.0f}")

# ─── Step 3: List your active bookings ───
mine = requests.get(f'{BASE}/v1/storage/bookings', headers=HEADERS, params={'status': 'active'}).json()
print(f"Active bookings: {mine['meta']['total']}")`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

// ─── Step 1: Browse available warehouses ───
var facilities = await http.GetFromJsonAsync<JsonElement>(
    "/v1/storage/facilities?city=Lagos&type=warehouse&min_slots=10");
Console.WriteLine($"Found {facilities.GetProperty("meta").GetProperty("total")} warehouses");
foreach (var f in facilities.GetProperty("data").EnumerateArray())
    Console.WriteLine($"  {f.GetProperty("name")} — {f.GetProperty("available_slots")} slots @ NGN {f.GetProperty("price_per_slot")}/slot");

// ─── Step 2: Book 10 slots for 30 days ───
var res = await http.PostAsJsonAsync("/v1/storage/bookings", new
{
    facility_id = facilities.GetProperty("data")[0].GetProperty("id").GetString(),
    slots_needed = 10,
    start_date = "2026-11-01T00:00:00Z",
    duration_days = 30,
    storage_category = "agricultural",
    perishable_type = "non_perishable",
});
var booking = (await res.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
Console.WriteLine($"Booked! ID: {booking.GetProperty("id")} · Total: NGN {booking.GetProperty("total_price")}");

// ─── Step 3: List your active bookings ───
var mine = await http.GetFromJsonAsync<JsonElement>("/v1/storage/bookings?status=active");
Console.WriteLine($"Active bookings: {mine.GetProperty("meta").GetProperty("total")}");`,
    java: `import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

public class StorageBooking {
    static final HttpClient http = HttpClient.newHttpClient();
    static final ObjectMapper mapper = new ObjectMapper();
    static final String KEY = System.getenv("STRAPQ_API_KEY");

    static JsonNode call(String method, String path, String body) throws Exception {
        var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com" + path))
            .header("X-API-Key", KEY).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody()
                                         : HttpRequest.BodyPublishers.ofString(body))
            .build();
        return mapper.readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body());
    }

    public static void main(String[] args) throws Exception {
        // ─── Step 1: Browse available warehouses ───
        var facilities = call("GET", "/v1/storage/facilities?city=Lagos&type=warehouse&min_slots=10", null);
        System.out.println("Found " + facilities.path("meta").path("total").asInt() + " warehouses");
        facilities.path("data").forEach(f -> System.out.println("  " + f.path("name").asText()
            + " — " + f.path("available_slots").asInt() + " slots @ NGN " + f.path("price_per_slot").asInt() + "/slot"));

        // ─── Step 2: Book 10 slots for 30 days ───
        var body = """
            { "facility_id": "%s", "slots_needed": 10, "start_date": "2026-11-01T00:00:00Z",
              "duration_days": 30, "storage_category": "agricultural", "perishable_type": "non_perishable" }
            """.formatted(facilities.path("data").get(0).path("id").asText());
        var booking = call("POST", "/v1/storage/bookings", body).path("data");
        System.out.println("Booked! ID: " + booking.path("id").asText()
            + " · Total: NGN " + booking.path("total_price").asInt());

        // ─── Step 3: List your active bookings ───
        var mine = call("GET", "/v1/storage/bookings?status=active", null);
        System.out.println("Active bookings: " + mine.path("meta").path("total").asInt());
    }
}`,
};

export const GUIDE_FULL_FLOW = {
    node: `const BASE = 'https://api.strapq.com';
const headers = { 'X-API-Key': process.env.STRAPQ_API_KEY, 'Content-Type': 'application/json' };
const get = path => fetch(BASE + path, { headers }).then(r => r.json());

// ─── Create a shipment ───
const shipment = await fetch(BASE + '/v1/shipments', {
  method: 'POST',
  headers: { ...headers, 'X-Idempotency-Key': 'order-12345' },
  body: JSON.stringify({
    type: 'delivery',
    pickup: { city: 'Lagos', address: '12 Broad St, Lagos Island', contact_phone: '+2348012345678' },
    delivery: { city: 'Ibadan', address: '8 Ring Road', contact_name: 'Mrs Okafor', contact_phone: '+2348098765432' },
    items: [{ name: 'Electronics', quantity: 2, weight_kg: 3.5 }],
    urgency: 'instant',
    metadata: { order_id: 'ORD-12345' },
  }),
}).then(r => r.json());
const code = shipment.data.tracking_code;
console.log('Created', code, shipment.data.status);

// ─── Track it ───
const tracking = await get('/v1/tracking/' + code);
console.log('Status:', tracking.data.status, 'ETA:', tracking.data.eta_minutes);

// ─── Wallet + recent transactions ───
const balance = await get('/v1/accounts/balance');
console.log('Wallet: NGN', balance.data.wallet_balance);
const txns = await get('/v1/accounts/transactions?per_page=5');
txns.data.forEach(t => console.log((t.type === 'credit' ? '+' : '-') + t.amount, t.description));

// ─── Fleet ───
const vehicles = await get('/v1/fleet/vehicles');
console.log('Fleet:', vehicles.meta.total, 'vehicles');`,
    python: `import os
import requests

BASE = 'https://api.strapq.com'
HEADERS = {'X-API-Key': os.environ['STRAPQ_API_KEY']}

# ─── Create a shipment ───
shipment = requests.post(f'{BASE}/v1/shipments', headers={**HEADERS, 'X-Idempotency-Key': 'order-12345'}, json={
    'type': 'delivery',
    'pickup': {'city': 'Lagos', 'address': '12 Broad St, Lagos Island', 'contact_phone': '+2348012345678'},
    'delivery': {'city': 'Ibadan', 'address': '8 Ring Road', 'contact_name': 'Mrs Okafor',
                 'contact_phone': '+2348098765432'},
    'items': [{'name': 'Electronics', 'quantity': 2, 'weight_kg': 3.5}],
    'urgency': 'instant',
    'metadata': {'order_id': 'ORD-12345'},
}).json()
code = shipment['data']['tracking_code']
print('Created', code, shipment['data']['status'])

# ─── Track it ───
tracking = requests.get(f'{BASE}/v1/tracking/{code}', headers=HEADERS).json()['data']
print('Status:', tracking['status'], 'ETA:', tracking.get('eta_minutes'))

# ─── Wallet + recent transactions ───
balance = requests.get(f'{BASE}/v1/accounts/balance', headers=HEADERS).json()['data']
print(f"Wallet: NGN {balance['wallet_balance']:,.0f}")
txns = requests.get(f'{BASE}/v1/accounts/transactions', headers=HEADERS, params={'per_page': 5}).json()
for t in txns['data']:
    print(('+' if t['type'] == 'credit' else '-') + f"{t['amount']:,.0f}", t['description'])

# ─── Fleet ───
vehicles = requests.get(f'{BASE}/v1/fleet/vehicles', headers=HEADERS).json()
print('Fleet:', vehicles['meta']['total'], 'vehicles')`,
    csharp: `using System.Net.Http.Json;
using System.Text.Json;

using var http = new HttpClient { BaseAddress = new Uri("https://api.strapq.com") };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("STRAPQ_API_KEY"));

// ─── Create a shipment ───
var create = new HttpRequestMessage(HttpMethod.Post, "/v1/shipments")
{
    Content = JsonContent.Create(new
    {
        type = "delivery",
        pickup = new { city = "Lagos", address = "12 Broad St, Lagos Island", contact_phone = "+2348012345678" },
        delivery = new { city = "Ibadan", address = "8 Ring Road", contact_name = "Mrs Okafor", contact_phone = "+2348098765432" },
        items = new[] { new { name = "Electronics", quantity = 2, weight_kg = 3.5 } },
        urgency = "instant",
        metadata = new { order_id = "ORD-12345" },
    }),
};
create.Headers.Add("X-Idempotency-Key", "order-12345");
var shipment = (await (await http.SendAsync(create)).Content.ReadFromJsonAsync<JsonElement>()).GetProperty("data");
var code = shipment.GetProperty("tracking_code").GetString();
Console.WriteLine($"Created {code} {shipment.GetProperty("status")}");

// ─── Track it ───
var tracking = (await http.GetFromJsonAsync<JsonElement>($"/v1/tracking/{code}")).GetProperty("data");
Console.WriteLine($"Status: {tracking.GetProperty("status")} ETA: {tracking.GetProperty("eta_minutes")}");

// ─── Wallet + recent transactions ───
var balance = (await http.GetFromJsonAsync<JsonElement>("/v1/accounts/balance")).GetProperty("data");
Console.WriteLine($"Wallet: NGN {balance.GetProperty("wallet_balance")}");
var txns = await http.GetFromJsonAsync<JsonElement>("/v1/accounts/transactions?per_page=5");
foreach (var t in txns.GetProperty("data").EnumerateArray())
    Console.WriteLine($"{(t.GetProperty("type").GetString() == "credit" ? "+" : "-")}{t.GetProperty("amount")} {t.GetProperty("description")}");

// ─── Fleet ───
var vehicles = await http.GetFromJsonAsync<JsonElement>("/v1/fleet/vehicles");
Console.WriteLine($"Fleet: {vehicles.GetProperty("meta").GetProperty("total")} vehicles");`,
    java: `import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.*;

public class FullFlow {
    static final HttpClient http = HttpClient.newHttpClient();
    static final ObjectMapper mapper = new ObjectMapper();
    static final String KEY = System.getenv("STRAPQ_API_KEY");

    static JsonNode get(String path) throws Exception {
        var req = HttpRequest.newBuilder(URI.create("https://api.strapq.com" + path)).header("X-API-Key", KEY).build();
        return mapper.readTree(http.send(req, HttpResponse.BodyHandlers.ofString()).body());
    }

    public static void main(String[] args) throws Exception {
        // ─── Create a shipment ───
        var body = """
            { "type": "delivery",
              "pickup": { "city": "Lagos", "address": "12 Broad St, Lagos Island", "contact_phone": "+2348012345678" },
              "delivery": { "city": "Ibadan", "address": "8 Ring Road", "contact_name": "Mrs Okafor",
                            "contact_phone": "+2348098765432" },
              "items": [{ "name": "Electronics", "quantity": 2, "weight_kg": 3.5 }],
              "urgency": "instant", "metadata": { "order_id": "ORD-12345" } }
            """;
        var create = HttpRequest.newBuilder(URI.create("https://api.strapq.com/v1/shipments"))
            .header("X-API-Key", KEY).header("Content-Type", "application/json")
            .header("X-Idempotency-Key", "order-12345")
            .POST(HttpRequest.BodyPublishers.ofString(body)).build();
        var shipment = mapper.readTree(http.send(create, HttpResponse.BodyHandlers.ofString()).body()).path("data");
        var code = shipment.path("tracking_code").asText();
        System.out.println("Created " + code + " " + shipment.path("status").asText());

        // ─── Track it ───
        var tracking = get("/v1/tracking/" + code).path("data");
        System.out.println("Status: " + tracking.path("status").asText() + " ETA: " + tracking.path("eta_minutes").asText());

        // ─── Wallet + recent transactions ───
        System.out.println("Wallet: NGN " + get("/v1/accounts/balance").path("data").path("wallet_balance").asLong());
        get("/v1/accounts/transactions?per_page=5").path("data").forEach(t -> System.out.println(
            ("credit".equals(t.path("type").asText()) ? "+" : "-") + t.path("amount").asLong()
                + " " + t.path("description").asText()));

        // ─── Fleet ───
        System.out.println("Fleet: " + get("/v1/fleet/vehicles").path("meta").path("total").asInt() + " vehicles");
    }
}`,
};
