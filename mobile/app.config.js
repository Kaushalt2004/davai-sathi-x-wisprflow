module.exports = ({config}) => {
  const projectId = process.env.EXPO_PUBLIC_EAS_PROJECT_ID;
  const googleServicesFile = process.env.DAWAI_GOOGLE_SERVICES_FILE;
  return {
    ...config,
    name: "Dawai Saathi",
    slug: "dawai-saathi",
    version: "1.0.0",
    scheme: "dawaisaathi",
    orientation: "default",
    userInterfaceStyle: "light",
    icon: "./assets/icon.png",
    ios: {
      ...config.ios,
      bundleIdentifier: config.ios?.bundleIdentifier ?? "com.dawaisaathi.companion",
      supportsTablet: true,
      infoPlist: {...config.ios?.infoPlist,ITSAppUsesNonExemptEncryption:false},
    },
    android: {
      ...config.android,
      package: config.android?.package ?? "com.dawaisaathi.companion",
      adaptiveIcon: {foregroundImage:"./assets/adaptive-icon.png",backgroundColor:"#195e43"},
      ...(googleServicesFile ? {googleServicesFile} : {}),
    },
    plugins: [
      "expo-audio",
      ["expo-speech-recognition", {
        microphonePermission: "Allow Dawai Saathi to listen during your medicine check-in.",
        speechRecognitionPermission: "Allow Dawai Saathi to turn your check-in speech into text.",
        androidSpeechServicePackages: ["com.google.android.googlequicksearchbox"],
      }],
      ["expo-notifications", {icon:"./assets/notification-icon.png",color:"#195e43",defaultChannel:"dawai"}],
      "expo-secure-store",
    ],
    extra: {...config.extra, ...(projectId ? {eas:{projectId}} : {})},
  };
};
