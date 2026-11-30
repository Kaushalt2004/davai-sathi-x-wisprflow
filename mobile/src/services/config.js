import { Platform } from 'react-native';

// In development: Android emulator uses 10.0.2.2 to access host machine; iOS uses localhost
const HOST = Platform.OS === 'android' ? 'http://10.0.2.2:8000' : 'http://localhost:8000';

export const CONFIG = {
  API_BASE: HOST,
  PARENT_ID: 'parent_aaji_001',
  DEFAULT_LANGUAGE: 'Marathi',
  SPEECH_RATE: 0.82,
  EMERGENCY_PHONE: '108',
  CAREGIVER_PHONE: '+919820199999'
};
