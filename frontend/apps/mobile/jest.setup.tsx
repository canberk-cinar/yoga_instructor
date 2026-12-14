// expo-secure-store has no native module under Jest: an in-memory stand-in.
jest.mock("expo-secure-store", () => {
  const data = new Map<string, string>();
  return {
    getItemAsync: jest.fn(async (k: string) => data.get(k) ?? null),
    setItemAsync: jest.fn(async (k: string, v: string) => void data.set(k, v)),
    deleteItemAsync: jest.fn(async (k: string) => void data.delete(k)),
    AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 1,
    __reset: () => data.clear(),
  };
});

// Fonts load instantly under Jest (the root layout waits for them).
jest.mock("@expo-google-fonts/inter", () => ({
  useFonts: () => [true, null],
  Inter_400Regular: 1,
  Inter_500Medium: 2,
  Inter_600SemiBold: 3,
}));

// The camera and gallery are native: each test says what the picker returns.
jest.mock("expo-image-picker", () => ({
  UIImagePickerPreferredAssetRepresentationMode: { Compatible: "compatible" },
  requestCameraPermissionsAsync: jest.fn(async () => ({ granted: true })),
  launchCameraAsync: jest.fn(async () => ({ canceled: true, assets: null })),
  launchImageLibraryAsync: jest.fn(async () => ({ canceled: true, assets: null })),
}));

// Sharing / file system are native; the data export test checks the call only.
jest.mock("expo-sharing", () => ({ shareAsync: jest.fn(async () => undefined) }));
jest.mock("expo-file-system", () => {
  const disk = new Map<string, string>();
  class File {
    uri: string;
    constructor(...parts: unknown[]) {
      this.uri = `file:///cache/${String(parts.at(-1))}`;
    }
    get exists() {
      return disk.has(this.uri);
    }
    create() {
      disk.set(this.uri, "");
    }
    delete() {
      disk.delete(this.uri);
    }
    write(text: string) {
      disk.set(this.uri, text);
    }
    textSync() {
      return disk.get(this.uri) ?? "";
    }
    static __reset() {
      disk.clear();
    }
    // Native network tasks: tests set the answers on the two mocks.
    createUploadTask(url: string, options: unknown) {
      return { uploadAsync: () => File.upload(url, options) };
    }
    static upload = jest.fn(async (_url: string, _options: unknown) => ({
      status: 202,
      body: "{}",
      headers: {},
    }));
    static downloadFileAsync = jest.fn(async (_url: string, destination: unknown) => destination);
  }
  return { File, Paths: { cache: "cache" }, UploadType: { BINARY_CONTENT: 0, MULTIPART: 1 } };
});

// Push is native: tests that need it set the answers and a project id themselves.
jest.mock("expo-notifications", () => ({
  AndroidImportance: { DEFAULT: 5 },
  setNotificationChannelAsync: jest.fn(async () => null),
  setNotificationHandler: jest.fn(),
  getPermissionsAsync: jest.fn(async () => ({ granted: false, canAskAgain: true })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true, canAskAgain: true })),
  getExpoPushTokenAsync: jest.fn(async () => ({ data: "ExponentPushToken[test]" })),
  getLastNotificationResponse: jest.fn(() => null),
  clearLastNotificationResponse: jest.fn(),
  addNotificationResponseReceivedListener: jest.fn(() => ({ remove: jest.fn() })),
  addNotificationReceivedListener: jest.fn(() => ({ remove: jest.fn() })),
}));

// The map is native: a stand-in that renders its markers and lets a test move it.
jest.mock("@maplibre/maplibre-react-native", () => {
  const { View } = jest.requireActual("react-native");
  return {
    Map: (props: object) => <View testID="map" {...props} />,
    Camera: () => null,
    Marker: ({ children }: { children: unknown }) => children,
  };
});

// The system file picker is native.
jest.mock("expo-document-picker", () => ({
  getDocumentAsync: jest.fn(async () => ({ canceled: true, assets: null })),
}));

// Narration uses the phone's text-to-speech.
jest.mock("expo-speech", () => ({ speak: jest.fn(), stop: jest.fn() }));

// The video player is native: a stand-in view and a player that only holds its position.
jest.mock("expo-video", () => {
  const { View } = jest.requireActual("react-native");
  return {
    useVideoPlayer: (_source: string, setup?: (p: object) => void) => {
      const player = { muted: false, currentTime: 0, seekBy: () => {}, addListener: () => ({ remove() {} }) };
      setup?.(player);
      return player;
    },
    VideoView: () => <View testID="video" />,
  };
});
