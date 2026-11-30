import React, { useState, useEffect } from 'react';
import {
  StyleSheet,
  Text,
  View,
  ScrollView,
  ActivityIndicator
} from 'react-native';
import { api } from '../services/api';
import { CONFIG } from '../services/config';

export default function CogniCoreScreen() {
  const [loading, setLoading] = useState(true);
  const [cognicoreData, setCognicoreData] = useState(null);

  useEffect(() => {
    loadMemory();
  }, []);

  const loadMemory = async () => {
    try {
      setLoading(true);
      const data = await api.getCogniCoreMemory(CONFIG.PARENT_ID);
      setCognicoreData(data);
      setLoading(false);
    } catch (e) {
      console.log('Error loading CogniCore memory:', e);
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#7C3AED" />
        <Text style={styles.loadingText}>Accessing CogniCore Memory...</Text>
      </View>
    );
  }

  const facts = (cognicoreData?.semantic_facts || []).filter(f => f.fact_type === 'CONFIRMED_FACT');
  const uncertain = (cognicoreData?.semantic_facts || []).filter(f => f.fact_type === 'UNCERTAIN');
  const inferred = (cognicoreData?.semantic_facts || []).filter(f => f.fact_type === 'INFERRED');

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* Banner */}
      <View style={styles.banner}>
        <Text style={styles.bannerBadge}>COGNICORE™ MEMORY ENGINE</Text>
        <Text style={styles.bannerTitle}>Cognitive Memory Architecture</Text>
        <Text style={styles.bannerDesc}>
          Persistent cross-session recall with strict parent isolation. Formatted context brief injected before every voice check-in.
        </Text>
      </View>

      {/* Formatted Prompt Context Brief */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Injected Context Brief</Text>
        <View style={styles.codeBox}>
          <Text style={styles.codeText}>{cognicoreData?.formatted_prompt_brief || 'None'}</Text>
        </View>
      </View>

      {/* 3 Pillars */}
      <View style={styles.card}>
        <Text style={[styles.cardTitle, { color: '#059669' }]}>✓ Confirmed Facts</Text>
        {facts.map((f, i) => (
          <Text key={i} style={styles.factItem}>• {f.content}</Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={[styles.cardTitle, { color: '#D97706' }]}>❓ Uncertain Statements</Text>
        {uncertain.map((u, i) => (
          <Text key={i} style={styles.factItem}>• {u.content}</Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={[styles.cardTitle, { color: '#7C3AED' }]}>🧠 Inferred Insights</Text>
        {inferred.map((inf, i) => (
          <Text key={i} style={styles.factItem}>• {inf.content}</Text>
        ))}
      </View>

      {/* Episodic Memories */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Recent Episodic Memories</Text>
        {(cognicoreData?.recent_episodes || []).slice(0, 4).map((ep, idx) => (
          <View key={idx} style={styles.epBox}>
            <View style={styles.epRow}>
              <Text style={styles.epMed}>{ep.medicine_name} ({ep.prescribed_dose})</Text>
              <Text style={styles.epStatus}>{ep.dose_status}</Text>
            </View>
            <Text style={styles.epTranscript}>"{ep.raw_user_transcript || '(Check-in initiated)'}"</Text>
            {ep.symptoms?.length > 0 && (
              <Text style={styles.epSymptom}>Symptom: {ep.symptoms.join(', ')}</Text>
            )}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#FAF8F5' },
  content: { padding: 16, paddingBottom: 40 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  loadingText: { marginTop: 10, fontSize: 15, fontWeight: '700', color: '#7C3AED' },

  banner: { backgroundColor: '#4C1D95', borderRadius: 20, padding: 18, marginBottom: 16 },
  bannerBadge: { fontSize: 11, fontWeight: '800', color: '#C4B5FD', letterSpacing: 0.5 },
  bannerTitle: { fontSize: 22, fontWeight: '900', color: '#FFFFFF', marginTop: 4 },
  bannerDesc: { fontSize: 13, color: '#DDD6FE', marginTop: 4, lineHeight: 18 },

  card: { backgroundColor: '#FFFFFF', borderRadius: 18, padding: 16, marginBottom: 14, borderWidth: 1, borderColor: '#E2E8F0' },
  cardTitle: { fontSize: 16, fontWeight: '800', color: '#0F172A', marginBottom: 10 },

  codeBox: { backgroundColor: '#0F172A', padding: 12, borderRadius: 12 },
  codeText: { color: '#34D399', fontFamily: 'monospace', fontSize: 12, lineHeight: 18 },

  factItem: { fontSize: 13, color: '#334155', marginBottom: 6, lineHeight: 18 },

  epBox: { backgroundColor: '#F8FAFC', padding: 12, borderRadius: 12, marginBottom: 8, borderWidth: 1, borderColor: '#E2E8F0' },
  epRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  epMed: { fontSize: 14, fontWeight: '800', color: '#0F172A' },
  epStatus: { fontSize: 12, fontWeight: '800', color: '#15803D' },
  epTranscript: { fontSize: 12, color: '#64748B', fontStyle: 'italic', marginTop: 4 },
  epSymptom: { fontSize: 12, fontWeight: '700', color: '#DC2626', marginTop: 4 }
});
