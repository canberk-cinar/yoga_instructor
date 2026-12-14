// A cold cache (CI) transforms the screens during the first render: give the queries time.
import { configure } from "@testing-library/react-native";

configure({ asyncUtilTimeout: 15_000 });
