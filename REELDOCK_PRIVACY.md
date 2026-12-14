# ReelDock Privacy Policy

Effective Date: 2026-12-14

ReelDock is a client application designed to connect to user-managed personal media servers (such as Jellyfin, Emby, and self-hosted Amane NAS instances).

## 1. Data We Do Not Collect
- ReelDock does **not** include third-party advertising SDKs, behavioral analytics, or cross-app tracking.
- ReelDock does **not** operate relay servers that inspect, collect, or store your media library metadata, watch history, or search queries.

## 2. Local Storage, Credentials & Retention
- Server profiles (server name, address, server type, username, and user ID) and user interface preferences are stored locally on your device using `UserDefaults`.
- Passwords entered for Jellyfin or Emby sign-in are used only to authenticate directly with your server and exchange for an access token; ReelDock does **not** persist your raw password. Access tokens and Amane API tokens are stored exclusively in the Apple iOS Keychain (`kSecAttrAccessibleWhenUnlockedThisDeviceOnly`).
- Network requests and artwork fetches are sent directly to the server addresses you configure.
- **Retention & Deletion**: Server profiles and Keychain tokens remain stored locally on your device until you explicitly delete them in ReelDock using **Remove Server** (swipe left or long-press a server and choose Delete, which immediately deletes its local profile, Keychain token, and any associated WebKit data store). Because iOS Keychain items can persist across app uninstalls, please use **Remove Server** in ReelDock if you wish to erase stored credentials from Keychain before uninstalling.

## 3. In-App Purchases
- Optional Pro subscriptions and lifetime unlocks are processed directly by Apple StoreKit 2 and the App Store. ReelDock does not collect or receive your payment card or billing details.

## 4. Local Network Access
- ReelDock requests Local Network permission (`NSLocalNetworkUsageDescription`) solely to discover and connect to media servers on your local network.

## 5. Contact & Support
- For privacy questions or support requests, please open an issue at https://github.com/jjlian197/amane-ios/issues.
