/**
 * Medicine Reminder and Push Notifications Service
 * Schedules local alerts for morning & evening medications
 */

import { Platform } from 'react-native';

export class NotificationService {
  static async setupNotifications() {
    try {
      const Notifications = await import('expo-notifications');
      Notifications.setNotificationHandler({
        handleNotification: async () => ({
          shouldShowAlert: true,
          shouldPlaySound: true,
          shouldSetBadge: false,
        }),
      });

      const { status: existingStatus } = await Notifications.getPermissionsAsync();
      let finalStatus = existingStatus;
      if (existingStatus !== 'granted') {
        const { status } = await Notifications.requestPermissionsAsync();
        finalStatus = status;
      }
      return finalStatus === 'granted';
    } catch (e) {
      console.log('Notifications not supported in simulator/environment:', e);
      return false;
    }
  }

  static async scheduleMedicineReminder(medicineName, dose, timeStr, hour = 8, minute = 0) {
    try {
      const Notifications = await import('expo-notifications');
      await Notifications.scheduleNotificationAsync({
        content: {
          title: `💊 Dawai Saathi — ${medicineName} Time`,
          body: `Namaskar Aaji, ${medicineName} (${dose}) lene ka samay ho gaya hai. Baat karein button dabayein!`,
          data: { medicineName, dose, timeStr },
          sound: true,
        },
        trigger: {
          hour: hour,
          minute: minute,
          repeats: true,
        },
      });
      console.log(`Scheduled reminder for ${medicineName} at ${hour}:${minute}`);
    } catch (e) {
      console.log('Error scheduling notification:', e);
    }
  }
}
