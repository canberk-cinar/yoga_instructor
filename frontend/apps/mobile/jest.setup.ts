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
