import React, { useState, useEffect } from 'react';
import {
  StyleSheet,
  Text,
  View,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Modal,
  Alert
} from 'react-native';
import { api } from '../services/api';
import { CONFIG } from '../services/config';

export default function CaregiverScreen() {
  const [loading, setLoading] = useState(true);
  const [summary, setSummary] = useState(null);
  const [medicines, setMedicines] = useState([]);
  const [history, setHistory] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [whatsappModal, setWhatsappModal] = useState(false);
  const [whatsappPreviews, setWhatsappPreviews] = useState([]);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      const [sumData, medData, histData, alertData] = await Promise.all([
        api.getDashboardSummary(CONFIG.PARENT_ID),
        api.getMedicines(CONFIG.PARENT_ID),
        api.getAdherenceHistory(CONFIG.PARENT_ID),
        api.getAlerts(CONFIG.PARENT_ID)
      ]);
      setSummary(sumData);
      setMedicines(medData);
      setHistory(histData);
      setAlerts(alertData);
      setLoading(false);
    } catch (e) {
      console.log('Error loading caregiver dashboard:', e);
      setLoading(false);
    }
  };

  const handleRefill = async (medicineId) => {
    try {
      await api.refillMedicine(medicineId, 30);
      Alert.alert('Success', 'Refilled 30 pills.');
      loadData();
    } catch (e) {
      Alert.alert('Error', 'Refill failed.');
    }
  };

  const handleAcknowledge = async (alertId) => {
    try {
      await api.acknowledgeAlert(alertId);
      loadData();
    } catch (e) {
      console.log('Ack error:', e);
    }
  };

  const openWhatsAppModal = async () => {
    try {
      const previews = await api.getWhatsAppPreviews(CONFIG.PARENT_ID);
      setWhatsappPreviews(previews);
      setWhatsappModal(true);
    } catch (e) {
      Alert.alert('Notice', 'Could not load WhatsApp preview.');
    }
  };

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#15803D" />
        <Text style={styles.loadingText}>Loading Caregiver Portal...</Text>
      </View>
    );
  }

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* Header Profile */}
      <View style={styles.headerCard}>
        <View style={styles.headerRow}>
          <Text style={styles.portalTag}>CAREGIVER PORTAL</Text>
          <TouchableOpacity style={styles.waBtn} onPress={openWhatsAppModal}>
            <Text style={styles.waBtnText}>💬 WhatsApp Preview</Text>
          </TouchableOpacity>
        </View>
        <Text style={styles.title}>Aaji's Health Dashboard</Text>
        <Text style={styles.subtitle}>Caregiver: Rohan (Son) • Language: Marathi • Age: 68</Text>
      </View>

      {/* KPI Stats Grid */}
      <View style={styles.statsGrid}>
        <View style={styles.statBox}>
          <Text style={styles.statLabel}>Today's Adherence</Text>
          <Text style={styles.statValue}>{summary?.today_adherence_percent || 100}%</Text>
          <Text style={styles.statSub}>{summary?.taken_today || 2} / {summary?.total_scheduled_today || 2} taken</Text>
        </View>
        <View style={styles.statBox}>
          <Text style={styles.statLabel}>Missed Doses (7d)</Text>
          <Text style={[styles.statValue, { color: '#D97706' }]}>{summary?.missed_today || 1}</Text>
          <Text style={styles.statSub}>Day -4 Sugar tablet</Text>
        </View>
        <View style={styles.statBox}>
          <Text style={styles.statLabel}>Reported Symptoms</Text>
          <Text style={[styles.statValue, { color: '#E11D48' }]}>{summary?.reported_symptoms_count || 1}</Text>
          <Text style={styles.statSub}>Dizziness yesterday</Text>
        </View>
        <View style={styles.statBox}>
          <Text style={styles.statLabel}>Low Stock Alert</Text>
          <Text style={[styles.statValue, { color: '#B45309' }]}>{summary?.low_stock_medicines_count || 1}</Text>
          <Text style={styles.statSub}>Sugar tablet: 4 pills</Text>
        </View>
      </View>

      {/* Prescribed Medications */}
      <View style={styles.sectionCard}>
        <Text style={styles.sectionTitle}>Prescribed Medications</Text>
        <Text style={styles.sectionSubtitle}>Preserved exact doses & schedules entered by caregiver.</Text>

        {medicines.map((m) => {
          const isLow = m.remaining_pills <= m.refill_threshold;
          return (
            <View key={m.id} style={[styles.medItem, isLow && styles.medItemLow]}>
              <View style={{ flex: 1 }}>
                <View style={styles.medTitleRow}>
                  <Text style={styles.medName}>{m.name}</Text>
                  <Text style={styles.doseTag}>{m.prescribed_dose}</Text>
                </View>
                <Text style={styles.medTime}>{m.schedule_time_of_day} ({m.exact_scheduled_time})</Text>
              </View>
              <View style={styles.medRight}>
                <Text style={[styles.pillCount, isLow && { color: '#B45309' }]}>{m.remaining_pills} pills</Text>
                <TouchableOpacity style={styles.refillBtn} onPress={() => handleRefill(m.id)}>
                  <Text style={styles.refillBtnText}>+ Refill 30</Text>
                </TouchableOpacity>
              </View>
            </View>
          );
        })}
      </View>

      {/* 7-Day Adherence History */}
      <View style={styles.sectionCard}>
        <Text style={styles.sectionTitle}>7-Day Adherence Timeline</Text>
        {history.slice(0, 6).map((h, i) => (
          <View key={i} style={styles.historyRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.histDate}>{h.date} — <Text style={styles.histMed}>{h.medicine_name}</Text></Text>
              <Text style={styles.histNote}>{h.symptoms?.length > 0 ? `⚠️ Symptom: ${h.symptoms.join(', ')}` : (h.notes || 'Normal check-in')}</Text>
            </View>
            <View style={[styles.statusBadge, h.status === 'TAKEN' ? styles.statusTaken : styles.statusMissed]}>
              <Text style={styles.statusText}>{h.status}</Text>
            </View>
          </View>
        ))}
      </View>

      {/* Active Alerts */}
      <View style={styles.sectionCard}>
        <Text style={styles.sectionTitle}>Caregiver Alerts</Text>
        {alerts.map((a) => (
          <View key={a.id} style={styles.alertItem}>
            <View style={{ flex: 1 }}>
              <Text style={styles.alertTitle}>{a.title}</Text>
              <Text style={styles.alertMsg}>{a.message}</Text>
            </View>
            {!a.acknowledged ? (
              <TouchableOpacity style={styles.ackBtn} onPress={() => handleAcknowledge(a.id)}>
                <Text style={styles.ackBtnText}>Ack</Text>
              </TouchableOpacity>
            ) : (
              <Text style={styles.ackLabel}>✓</Text>
            )}
          </View>
        ))}
      </View>

      {/* Simulated WhatsApp Modal */}
      <Modal visible={whatsappModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.waHeader}>
              <Text style={styles.waHeaderTitle}>💬 WhatsApp Notification Preview</Text>
              <TouchableOpacity onPress={() => setWhatsappModal(false)}>
                <Text style={styles.waClose}>✕</Text>
              </TouchableOpacity>
            </View>
            <View style={styles.waDisclaimer}>
              <Text style={styles.waDisclaimerText}>⚠️ Simulated WhatsApp preview for caregiver Rohan.</Text>
            </View>
            <ScrollView style={styles.waScroll}>
              {whatsappPreviews.map((p, idx) => (
                <View key={idx} style={styles.waBubble}>
                  <Text style={styles.waText}>{p.message_text}</Text>
                  <Text style={styles.waTime}>{p.timestamp} ✓✓</Text>
                </View>
              ))}
            </ScrollView>
            <TouchableOpacity style={styles.waCloseBtn} onPress={() => setWhatsappModal(false)}>
              <Text style={styles.waCloseBtnText}>Close Preview</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#FAF8F5' },
  content: { padding: 16, paddingBottom: 40 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  loadingText: { marginTop: 10, fontSize: 15, fontWeight: '700', color: '#15803D' },

  headerCard: { backgroundColor: '#FFFFFF', borderRadius: 20, padding: 18, marginBottom: 16, borderWidth: 1, borderColor: '#E2E8F0' },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  portalTag: { fontSize: 11, fontWeight: '800', color: '#2563EB', letterSpacing: 0.5 },
  waBtn: { backgroundColor: '#25D366', paddingHorizontal: 10, paddingVertical: 5, borderRadius: 10 },
  waBtnText: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  title: { fontSize: 24, fontWeight: '900', color: '#0F172A' },
  subtitle: { fontSize: 13, color: '#64748B', marginTop: 2 },

  statsGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 16 },
  statBox: { width: '48%', backgroundColor: '#FFFFFF', borderRadius: 16, padding: 14, borderWidth: 1, borderColor: '#E2E8F0' },
  statLabel: { fontSize: 11, fontWeight: '800', color: '#64748B', textTransform: 'uppercase' },
  statValue: { fontSize: 24, fontWeight: '900', color: '#0F172A', marginTop: 4 },
  statSub: { fontSize: 11, color: '#64748B', marginTop: 2, fontWeight: '500' },

  sectionCard: { backgroundColor: '#FFFFFF', borderRadius: 20, padding: 18, marginBottom: 16, borderWidth: 1, borderColor: '#E2E8F0' },
  sectionTitle: { fontSize: 18, fontWeight: '800', color: '#0F172A' },
  sectionSubtitle: { fontSize: 12, color: '#64748B', marginBottom: 12 },

  medItem: { backgroundColor: '#F8FAFC', borderRadius: 14, padding: 12, marginBottom: 10, flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0' },
  medItemLow: { backgroundColor: '#FEF3C7', borderColor: '#FDE68A' },
  medTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  medName: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  doseTag: { fontSize: 12, fontWeight: '700', backgroundColor: '#E2E8F0', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6 },
  medTime: { fontSize: 12, color: '#64748B', marginTop: 2 },
  medRight: { alignItems: 'flex-end' },
  pillCount: { fontSize: 14, fontWeight: '800', color: '#0F172A' },
  refillBtn: { marginTop: 4, backgroundColor: '#FFFFFF', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, borderWidth: 1, borderColor: '#CBD5E1' },
  refillBtnText: { fontSize: 11, fontWeight: '700', color: '#334155' },

  historyRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  histDate: { fontSize: 13, fontWeight: '700', color: '#1E293B' },
  histMed: { color: '#0F172A', fontWeight: '800' },
  histNote: { fontSize: 11, color: '#64748B', marginTop: 2 },
  statusBadge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  statusTaken: { backgroundColor: '#DCFCE7' },
  statusMissed: { backgroundColor: '#FEE2E2' },
  statusText: { fontSize: 11, fontWeight: '800', color: '#0F172A' },

  alertItem: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 10, backgroundColor: '#FEF2F2', borderRadius: 12, marginBottom: 8 },
  alertTitle: { fontSize: 13, fontWeight: '800', color: '#991B1B' },
  alertMsg: { fontSize: 11, color: '#7F1D1D', marginTop: 2 },
  ackBtn: { backgroundColor: '#FFFFFF', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, borderWidth: 1, borderColor: '#FCA5A5' },
  ackBtnText: { fontSize: 11, fontWeight: '700', color: '#991B1B' },
  ackLabel: { fontSize: 14, fontWeight: '800', color: '#15803D' },

  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.6)', justifyContent: 'center', padding: 18 },
  modalCard: { backgroundColor: '#ECE5DD', borderRadius: 20, overflow: 'hidden', maxHeight: '80%' },
  waHeader: { backgroundColor: '#075E54', padding: 14, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  waHeaderTitle: { color: '#FFFFFF', fontWeight: '800', fontSize: 15 },
  waClose: { color: '#FFFFFF', fontSize: 18, fontWeight: 'bold' },
  waDisclaimer: { backgroundColor: '#FEF3C7', padding: 8 },
  waDisclaimerText: { fontSize: 11, color: '#92400E', fontWeight: '600', textAlign: 'center' },
  waScroll: { padding: 14 },
  waBubble: { backgroundColor: '#FFFFFF', padding: 12, borderRadius: 12, marginBottom: 10, elevation: 1 },
  waText: { fontSize: 13, color: '#1E293B', lineHeight: 18 },
  waTime: { fontSize: 10, color: '#64748B', textAlign: 'right', marginTop: 6 },
  waCloseBtn: { backgroundColor: '#25D366', padding: 14, alignItems: 'center' },
  waCloseBtnText: { color: '#FFFFFF', fontWeight: '800', fontSize: 14 }
});
