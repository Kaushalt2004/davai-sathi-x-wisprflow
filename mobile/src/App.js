import React, { useState, useEffect } from 'react';
import { StyleSheet, View, Text, TouchableOpacity, SafeAreaView, StatusBar } from 'react-native';
import ParentScreen from './screens/ParentScreen';
import CaregiverScreen from './screens/CaregiverScreen';
import CogniCoreScreen from './screens/CogniCoreScreen';
import { NotificationService } from './services/notifications';

export default function App() {
  const [activeTab, setActiveTab] = useState('parent'); // 'parent', 'caregiver', 'cognicore'
  const [language, setLanguage] = useState('Marathi');

  useEffect(() => {
    // Initialize push notification handlers & schedule medicine reminders
    NotificationService.setupNotifications();
    NotificationService.scheduleMedicineReminder('BP tablet', '5mg', '8:00 AM', 8, 0);
    NotificationService.scheduleMedicineReminder('Sugar tablet', '500mg', '8:00 PM', 20, 0);
  }, []);

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" backgroundColor="#FAF8F5" />

      {/* Top Header Bar */}
      <View style={styles.topBar}>
        <View style={styles.logoRow}>
          <Text style={styles.logoIcon}>💊</Text>
          <View>
            <Text style={styles.logoText}>Dawai Saathi</Text>
            <Text style={styles.subLogoText}>CogniCore™ Mobile</Text>
          </View>
        </View>

        {/* Language Switcher */}
        <TouchableOpacity
          style={styles.langButton}
          onPress={() => {
            const nextLang = language === 'Marathi' ? 'Hindi' : (language === 'Hindi' ? 'Hinglish' : 'Marathi');
            setLanguage(nextLang);
          }}
        >
          <Text style={styles.langButtonText}>🌐 {language}</Text>
        </TouchableOpacity>
      </View>

      {/* Screen View */}
      <View style={styles.screenContainer}>
        {activeTab === 'parent' && <ParentScreen language={language} />}
        {activeTab === 'caregiver' && <CaregiverScreen />}
        {activeTab === 'cognicore' && <CogniCoreScreen />}
      </View>

      {/* Bottom Navigation Tabs */}
      <View style={styles.bottomNav}>
        <TouchableOpacity
          style={[styles.navTab, activeTab === 'parent' && styles.navTabActive]}
          onPress={() => setActiveTab('parent')}
        >
          <Text style={styles.navIcon}>👵</Text>
          <Text style={[styles.navLabel, activeTab === 'parent' && styles.navLabelActive]}>Aaji</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.navTab, activeTab === 'caregiver' && styles.navTabActive]}
          onPress={() => setActiveTab('caregiver')}
        >
          <Text style={styles.navIcon}>👨‍⚕️</Text>
          <Text style={[styles.navLabel, activeTab === 'caregiver' && styles.navLabelActive]}>Caregiver</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.navTab, activeTab === 'cognicore' && styles.navTabActive]}
          onPress={() => setActiveTab('cognicore')}
        >
          <Text style={styles.navIcon}>🧠</Text>
          <Text style={[styles.navLabel, activeTab === 'cognicore' && styles.navLabelActive]}>CogniCore</Text>
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#FAF8F5' },
  topBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
  },
  logoRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  logoIcon: { fontSize: 24 },
  logoText: { fontSize: 18, fontWeight: '900', color: '#0F172A' },
  subLogoText: { fontSize: 11, fontWeight: '700', color: '#15803D' },
  langButton: { backgroundColor: '#F1F5F9', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 12 },
  langButtonText: { fontSize: 12, fontWeight: '800', color: '#334155' },

  screenContainer: { flex: 1 },

  bottomNav: {
    flexDirection: 'row',
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
    paddingVertical: 8,
    paddingHorizontal: 16,
  },
  navTab: { flex: 1, alignItems: 'center', paddingVertical: 6, borderRadius: 12 },
  navTabActive: { backgroundColor: '#F0FDF4' },
  navIcon: { fontSize: 20 },
  navLabel: { fontSize: 12, fontWeight: '700', color: '#64748B', marginTop: 2 },
  navLabelActive: { color: '#15803D', fontWeight: '900' }
});
