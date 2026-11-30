import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import {Platform} from "react-native";

const channelId="dawai";
Notifications.setNotificationHandler({handleNotification:async()=>({
  shouldShowBanner:true,shouldShowList:true,shouldPlaySound:true,shouldSetBadge:false,
})});

export async function enableNotifications() {
  if (Platform.OS==="android") {
    await Notifications.setNotificationChannelAsync(channelId,{name:"Dawai Saathi",importance:Notifications.AndroidImportance.HIGH});
  }
  const permission=await Notifications.requestPermissionsAsync();
  if (!permission.granted) throw new Error("Notification permission is turned off in your device settings.");
}

export async function pushToken() {
  const projectId=process.env.EXPO_PUBLIC_EAS_PROJECT_ID || Constants.expoConfig?.extra?.eas?.projectId || Constants.easConfig?.projectId;
  if (!projectId) return null;
  return (await Notifications.getExpoPushTokenAsync({projectId})).data;
}

export async function clearReminders() {
  const scheduled=await Notifications.getAllScheduledNotificationsAsync();
  for (const item of scheduled) {
    if (item.content.data?.action==="reminder") await Notifications.cancelScheduledNotificationAsync(item.identifier);
  }
}

export async function syncReminders(data) {
  const scheduled=await Notifications.getAllScheduledNotificationsAsync();
  const reminders=scheduled.filter(item=>item.content.data?.action==="reminder");
  const today=data.today.filter(dose=>dose.status!=="TAKEN").map(dose=>({day:data.date,...dose}));
  const future=[];
  const calendarDate=new Date(data.date+"T00:00:00Z");
  for (let offset=1; offset<=14; offset++) {
    const nextDay=new Date(calendarDate.getTime()+offset*86400000).toISOString().slice(0,10);
    for (const medicine of data.medicines) future.push({day:nextDay,time:medicine.time});
  }
  const limit=60;
  const times=[...new Set([...today,...future].map(dose=>Date.parse(dose.day+"T"+dose.time+":00+05:30")))]
    .filter(value=>Number.isFinite(value)&&value>Date.now()).sort((a,b)=>a-b).slice(0,limit);
  const prefix="dose-"+data.parent.id+"-";
  const desired=new Map(times.map(value=>[prefix+value,value]));
  for (const item of reminders) {
    if (desired.has(item.identifier)) desired.delete(item.identifier);
    else await Notifications.cancelScheduledNotificationAsync(item.identifier);
  }
  for (const [identifier,value] of desired) {
    await Notifications.scheduleNotificationAsync({
      identifier,
      content:{title:"Dawai Saathi",body:"Open the app to check your scheduled medicine.",data:{action:"reminder"},sound:"default"},
      trigger:{type:Notifications.SchedulableTriggerInputTypes.DATE,date:new Date(value),channelId},
    });
  }
}
