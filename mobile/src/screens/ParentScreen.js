import React, { useState, useEffect } from 'react';
import {
  StyleSheet,
  Text,
  View,
  TouchableOpacity,
  ScrollView,
  ActivityIndicator,
  Alert,
  Linking,
  Platform
} from 'react-native';
import * as Speech from 'expo-speech';
import { api } from '../services/api';
import { CONFIG } from '../services/config';

export default function ParentScreen({ language = 'Marathi' }) {
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState(null);
  const [spokenPrompt, setSpokenPrompt] = useState('Loading check-in...');
  const [isListening, setIsListening] = useState(false);
  const [userTranscript, setUserTranscript] = useState('Press the big green button and speak naturally.');
  const [doseTaken, setDoseTaken] = useState(false);
  const [isEmergency, setIsEmergency] = useState(false);
  const [emergencyGuidance, setEmergencyGuidance] = useState('');
  const [remainingPills, setRemainingPills] = useState(12);

  useEffect(() => {
    loadSession();
  }, [language]);

  const loadSession = async () => {
    try {
      setLoading(true);
      const data = await api.initiateCheckIn(CONFIG.PARENT_ID);
      setSession(data);
      setSpokenPrompt(data.spoken_greeting);
      if (data.medicine) {
        setRemainingPills(data.medicine.remaining_pills);
      }
      setLoading(false);
      speakPrompt(data.spoken_greeting);
    } catch (err) {
      console.log('Error initiating check-in:', err);
      setLoading(false);
      setSpokenPrompt('Namaskar Aaji! Aaj subah ki BP ki goli li kya?');
    }
  };

  const speakPrompt = (text) => {
    try {
      Speech.stop();
      Speech.speak(text, {
        language: language === 'Marathi' ? 'mr-IN' : 'hi-IN',
        rate: CONFIG.SPEECH_RATE,
        pitch: 1.05
      });
    } catch (e) {
      console.log('TTS error:', e);
    }
  };

  const handleTalkButtonPress = async () => {
    if (isListening) {
      setIsListening(false);
      return;
    }

    setIsListening(true);
    setUserTranscript('Listening to your voice... (Aapan bola...)');
    setDoseTaken(false);
    setIsEmergency(false);

    // Simulate speech-to-text response (or use native speech recognition)
    setTimeout(async () => {
      setIsListening(false);
      const sampleVoiceUtterance = language === 'Marathi'
        ? 'BP chi goli ghetli'
        : 'Haan, goli le li';

      setUserTranscript(`Aaji: "${sampleVoiceUtterance}"`);
      await sendResponse(sampleVoiceUtterance);
    }, 2800);
  };

  const handleBackupButton = async (value) => {
    setUserTranscript(`Button: ${value === 'TAKEN' ? 'Haan, li' : 'Nahi li'}`);
    await sendResponse(
      value === 'TAKEN' ? 'Haan, goli le li' : 'Nahi li',
      true,
      value
    );
  };

  const sendResponse = async (transcript, isBackup = false, backupVal = null) => {
    try {
      const resp = await api.respondCheckIn({
        session_id: session?.session_id || 'sess_mobile_001',
        parent_id: CONFIG.PARENT_ID,
        medicine_id: session?.medicine?.id || 'med_bp_001',
        user_transcript: transcript,
        is_backup_button: isBackup,
        backup_button_value: backupVal
      });

      setSpokenPrompt(resp.spoken_response);
      speakPrompt(resp.spoken_response);

      if (resp.dose_status === 'TAKEN') {
        setDoseTaken(true);
        setIsEmergency(false);
        setRemainingPills(resp.remaining_pills);
      } else if (resp.is_emergency) {
        setIsEmergency(true);
        setDoseTaken(false);
        setEmergencyGuidance(resp.emergency_guidance || 'Emergency alert sent. Call 108 immediately.');
      }
    } catch (err) {
      console.log('Error responding:', err);
      Alert.alert('Notice', 'Could not sync with backend. Please check server connection.');
    }
  };

  const callCaregiver = () => {
    Linking.openURL(`tel:${CONFIG.CAREGIVER_PHONE}`);
  };

  if (loading) {
    return (
      <View style={styles.centerContainer}>
        <ActivityIndicator size="large" color="#15803D" />
        <Text style={styles.loadingText}>Loading Aaji's Companion...</Text>
      </View>
    );
  }

  const med = session?.medicine;

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.contentContainer}>
      {/* Top Greeting Badge */}
      <View style={styles.greetingCard}>
        <View style={styles.greetingHeader}>
          <Text style={styles.badgeText}>AAJI'S MEDICINE COMPANION</Text>
          <View style={styles.langPill}>
            <Text style={styles.langPillText}>{language}</Text>
          </View>
        </View>
        <Text style={styles.greetingTitle}>Namaskar Aaji!</Text>
        <Text style={styles.greetingSubtitle}>
          {new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}
        </Text>
      </View>

      {/* Next Medicine Card */}
      <View style={styles.medicineCard}>
        <View style={styles.medHeaderRow}>
          <View style={styles.scheduleBadge}>
            <Text style={styles.scheduleBadgeText}>NEXT DOSE</Text>
          </View>
          <Text style={styles.scheduleTimeText}>{med?.schedule_time_of_day || 'Morning'} {med?.exact_scheduled_time || '8:00 AM'}</Text>
        </View>

        <View style={styles.medInfoRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.medName}>
              {med?.name || 'BP tablet'} <Text style={styles.medDose}>{med?.prescribed_dose || '5mg'}</Text>
            </Text>
            <Text style={styles.medInstructions}>{med?.instructions || 'After morning tea/breakfast'}</Text>
          </View>
          <View style={styles.pillBox}>
            <Text style={styles.pillBoxCount}>{remainingPills}</Text>
            <Text style={styles.pillBoxLabel}>pills</Text>
          </View>
        </View>
      </View>

      {/* Spoken Question Box */}
      <View style={styles.spokenQuestionBox}>
        <Text style={styles.spokenQuestionLabel}>🔊 DAWAI SAATHI AAWAAZ</Text>
        <Text style={styles.spokenQuestionText}>"{spokenPrompt}"</Text>
        <TouchableOpacity style={styles.replayButton} onPress={() => speakPrompt(spokenPrompt)}>
          <Text style={styles.replayButtonText}>🔄 Punha Aika (Listen Again)</Text>
        </TouchableOpacity>
      </View>

      {/* Big Green Circular Talk Button */}
      <View style={styles.talkButtonContainer}>
        <TouchableOpacity
          style={[styles.talkButton, isListening && styles.talkButtonListening]}
          onPress={handleTalkButtonPress}
          activeOpacity={0.8}
        >
          <Text style={styles.talkIcon}>🎤</Text>
          <Text style={styles.talkButtonLabel}>{isListening ? 'Listening...' : 'Baat Karein'}</Text>
          <Text style={styles.talkButtonSubLabel}>बोला / बात करें</Text>
        </TouchableOpacity>
      </View>

      {/* User Transcript display */}
      <Text style={styles.transcriptText}>{userTranscript}</Text>

      {/* Large Green Tick Dose Confirmed Overlay */}
      {doseTaken && (
        <View style={styles.doseTakenCard}>
          <Text style={styles.checkIcon}>✅</Text>
          <Text style={styles.doseTakenTitle}>{med?.name || 'BP tablet'} Record Zali! (Taken)</Text>
          <Text style={styles.doseTakenDesc}>Dhanyavaad Aaji! Remaining: {remainingPills} pills.</Text>
        </View>
      )}

      {/* Emergency Alert Banner */}
      {isEmergency && (
        <View style={styles.emergencyCard}>
          <Text style={styles.emergencyTitle}>🚨 Emergency Alert Sent</Text>
          <Text style={styles.emergencyDesc}>{emergencyGuidance}</Text>
          <TouchableOpacity style={styles.call108Button} onPress={() => Linking.openURL('tel:108')}>
            <Text style={styles.call108ButtonText}>Call 108 Emergency Now</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Large Backup Buttons: "Haan, Li" & "Nahi Li" */}
      <View style={styles.backupContainer}>
        <Text style={styles.backupHeader}>OR TAP TO CONFIRM:</Text>
        <View style={styles.backupRow}>
          <TouchableOpacity
            style={[styles.backupBtn, styles.btnHaan]}
            onPress={() => handleBackupButton('TAKEN')}
          >
            <Text style={styles.backupBtnText}>Haan, Li (हो)</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.backupBtn, styles.btnNahi]}
            onPress={() => handleBackupButton('NOT_TAKEN')}
          >
            <Text style={styles.backupBtnText}>Nahi Li (नाही)</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Emergency Contact */}
      <View style={styles.emergencyContactCard}>
        <View>
          <Text style={styles.contactLabel}>EMERGENCY CONTACT</Text>
          <Text style={styles.contactName}>Rohan (Beta) — +91 98201 99999</Text>
        </View>
        <TouchableOpacity style={styles.callBetaBtn} onPress={callCaregiver}>
          <Text style={styles.callBetaBtnText}>Call Beta</Text>
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#FAF8F5' },
  contentContainer: { padding: 18, paddingBottom: 40 },
  centerContainer: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#FAF8F5' },
  loadingText: { marginTop: 12, fontSize: 16, color: '#15803D', fontWeight: 'bold' },

  greetingCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 24,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#E8E2D9',
  },
  greetingHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  badgeText: { fontSize: 12, fontWeight: '800', color: '#15803D', letterSpacing: 0.5 },
  langPill: { backgroundColor: '#DCFCE7', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
  langPillText: { fontSize: 12, fontWeight: '700', color: '#166534' },
  greetingTitle: { fontSize: 32, fontWeight: '900', color: '#0F172A', marginTop: 8 },
  greetingSubtitle: { fontSize: 15, color: '#64748B', marginTop: 2, fontWeight: '500' },

  medicineCard: {
    backgroundColor: '#FEF3C7',
    borderRadius: 24,
    padding: 20,
    marginBottom: 16,
    borderWidth: 2,
    borderColor: '#FDE68A',
  },
  medHeaderRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  scheduleBadge: { backgroundColor: '#F59E0B', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, marginRight: 8 },
  scheduleBadgeText: { fontSize: 11, fontWeight: '800', color: '#FFFFFF' },
  scheduleTimeText: { fontSize: 14, fontWeight: '700', color: '#92400E' },
  medInfoRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  medName: { fontSize: 26, fontWeight: '900', color: '#1E293B' },
  medDose: { fontSize: 20, fontWeight: '700', color: '#B45309' },
  medInstructions: { fontSize: 14, color: '#475569', marginTop: 4, fontWeight: '500' },
  pillBox: { backgroundColor: '#FFFFFF', padding: 12, borderRadius: 16, alignItems: 'center', minWidth: 64 },
  pillBoxCount: { fontSize: 22, fontWeight: '900', color: '#0F172A' },
  pillBoxLabel: { fontSize: 11, color: '#64748B', fontWeight: '700' },

  spokenQuestionBox: {
    backgroundColor: '#FFFFFF',
    borderRadius: 20,
    padding: 18,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    alignItems: 'center',
  },
  spokenQuestionLabel: { fontSize: 12, fontWeight: '800', color: '#15803D', letterSpacing: 0.5, marginBottom: 6 },
  spokenQuestionText: { fontSize: 20, fontWeight: '800', color: '#0F172A', textAlign: 'center', lineHeight: 28 },
  replayButton: { marginTop: 10, backgroundColor: '#F0FDF4', paddingHorizontal: 14, paddingVertical: 6, borderRadius: 20, borderWidth: 1, borderColor: '#BBF7D0' },
  replayButtonText: { fontSize: 12, fontWeight: '700', color: '#15803D' },

  talkButtonContainer: { alignItems: 'center', marginVertical: 12 },
  talkButton: {
    width: 210,
    height: 210,
    borderRadius: 105,
    backgroundColor: '#15803D',
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 8,
    borderColor: '#DCFCE7',
    elevation: 8,
    shadowColor: '#15803D',
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.35,
    shadowRadius: 10,
  },
  talkButtonListening: { backgroundColor: '#D97706', borderColor: '#FEF3C7' },
  talkIcon: { fontSize: 54, marginBottom: 4 },
  talkButtonLabel: { fontSize: 26, fontWeight: '900', color: '#FFFFFF' },
  talkButtonSubLabel: { fontSize: 13, fontWeight: '700', color: '#DCFCE7', marginTop: 2 },

  transcriptText: { textAlign: 'center', fontSize: 14, color: '#64748B', fontStyle: 'italic', marginVertical: 8 },

  doseTakenCard: {
    backgroundColor: '#ECFDF5',
    borderRadius: 20,
    padding: 18,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: '#34D399',
    marginVertical: 12,
  },
  checkIcon: { fontSize: 36, marginBottom: 4 },
  doseTakenTitle: { fontSize: 20, fontWeight: '900', color: '#065F46' },
  doseTakenDesc: { fontSize: 14, color: '#047857', fontWeight: '600', marginTop: 4 },

  emergencyCard: {
    backgroundColor: '#FEF2F2',
    borderRadius: 20,
    padding: 18,
    borderWidth: 2,
    borderColor: '#EF4444',
    marginVertical: 12,
  },
  emergencyTitle: { fontSize: 20, fontWeight: '900', color: '#991B1B' },
  emergencyDesc: { fontSize: 14, color: '#B91C1C', marginTop: 4, fontWeight: '600' },
  call108Button: { marginTop: 12, backgroundColor: '#DC2626', padding: 12, borderRadius: 12, alignItems: 'center' },
  call108ButtonText: { color: '#FFFFFF', fontWeight: '900', fontSize: 15 },

  backupContainer: { marginTop: 16, paddingTop: 16, borderTopWidth: 1, borderTopColor: '#E2E8F0' },
  backupHeader: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.5, marginBottom: 10, textAlign: 'center' },
  backupRow: { flexDirection: 'row', gap: 12 },
  backupBtn: { flex: 1, paddingVertical: 18, borderRadius: 18, alignItems: 'center', elevation: 2 },
  btnHaan: { backgroundColor: '#16A34A' },
  btnNahi: { backgroundColor: '#E2E8F0' },
  backupBtnText: { fontSize: 20, fontWeight: '900', color: '#FFFFFF' },

  emergencyContactCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 20,
    padding: 16,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 20,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  contactLabel: { fontSize: 11, fontWeight: '800', color: '#64748B' },
  contactName: { fontSize: 14, fontWeight: '800', color: '#0F172A', marginTop: 2 },
  callBetaBtn: { backgroundColor: '#FEE2E2', paddingHorizontal: 14, paddingVertical: 8, borderRadius: 12 },
  callBetaBtnText: { color: '#DC2626', fontWeight: '800', fontSize: 13 }
});
