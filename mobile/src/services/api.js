import { CONFIG } from './config';

class DawaiSaathiApiClient {
  constructor(baseUrl = CONFIG.API_BASE) {
    this.baseUrl = baseUrl;
  }

  async initiateCheckIn(parentId = CONFIG.PARENT_ID, medicineId = null) {
    const res = await fetch(`${this.baseUrl}/api/checkin/initiate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ parent_id: parentId, medicine_id: medicineId })
    });
    if (!res.ok) throw new Error(`Initiate check-in failed: ${res.status}`);
    return await res.json();
  }

  async respondCheckIn(payload) {
    const res = await fetch(`${this.baseUrl}/api/checkin/respond`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) throw new Error(`Respond check-in failed: ${res.status}`);
    return await res.json();
  }

  async getDashboardSummary(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/dashboard/summary/${parentId}`);
    if (!res.ok) throw new Error(`Dashboard summary failed: ${res.status}`);
    return await res.json();
  }

  async getAdherenceHistory(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/dashboard/history/${parentId}`);
    if (!res.ok) throw new Error(`Adherence history failed: ${res.status}`);
    return await res.json();
  }

  async getCogniCoreMemory(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/dashboard/cognicore/${parentId}`);
    if (!res.ok) throw new Error(`CogniCore inspection failed: ${res.status}`);
    return await res.json();
  }

  async getMedicines(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/medicines/parent/${parentId}`);
    if (!res.ok) throw new Error(`Get medicines failed: ${res.status}`);
    return await res.json();
  }

  async refillMedicine(medicineId, pills = 30) {
    const res = await fetch(`${this.baseUrl}/api/medicines/${medicineId}/refill?added_pills=${pills}`, {
      method: 'PUT'
    });
    if (!res.ok) throw new Error(`Refill failed: ${res.status}`);
    return await res.json();
  }

  async getAlerts(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/alerts/parent/${parentId}`);
    if (!res.ok) throw new Error(`Get alerts failed: ${res.status}`);
    return await res.json();
  }

  async acknowledgeAlert(alertId) {
    const res = await fetch(`${this.baseUrl}/api/alerts/${alertId}/acknowledge`, {
      method: 'POST'
    });
    if (!res.ok) throw new Error(`Acknowledge alert failed: ${res.status}`);
    return await res.json();
  }

  async getWhatsAppPreviews(parentId = CONFIG.PARENT_ID) {
    const res = await fetch(`${this.baseUrl}/api/whatsapp/preview/${parentId}`);
    if (!res.ok) throw new Error(`WhatsApp preview failed: ${res.status}`);
    return await res.json();
  }
}

export const api = new DawaiSaathiApiClient();
