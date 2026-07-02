# D&D RPG Android App - Project Structure

## Overview
MVVM + Clean Architecture with Repository pattern, designed for scalability and maintainability.

---

## Directory Structure

```
app/src/main/
├── java/com/dndai/
│   ├── data/                          # Data Layer
│   │   ├── local/                     # Local persistence (Room, DataStore)
│   │   │   ├── dao/
│   │   │   │   ├── CharacterDao.kt
│   │   │   │   ├── MessageDao.kt
│   │   │   │   └── GameSessionDao.kt
│   │   │   ├── entity/                # Room entities
│   │   │   │   ├── CharacterEntity.kt
│   │   │   │   ├── MessageEntity.kt
│   │   │   │   └── GameSessionEntity.kt
│   │   │   ├── database/
│   │   │   │   └── DnDDatabase.kt     # Room database
│   │   │   └── datastore/
│   │   │       └── PreferencesManager.kt  # EncryptedSharedPreferences for API keys
│   │   ├── remote/                    # Remote API calls
│   │   │   ├── api/
│   │   │   │   ├── LlmProvider.kt     # Abstract interface for LLM providers
│   │   │   │   ├── AnthropicApiClient.kt  # Claude API implementation
│   │   │   │   ├── OpenAiApiClient.kt    # OpenAI API implementation
│   │   │   │   ├── models/
│   │   │   │   │   ├── AnthropicModels.kt
│   │   │   │   │   └── OpenAiModels.kt
│   │   │   │   └── StreamHandler.kt    # SSE streaming support
│   │   │   └── interceptor/
│   │   │       └── ApiKeyInterceptor.kt
│   │   ├── repository/                # Data layer repositories (DAO + API)
│   │   │   ├── GameRepository.kt
│   │   │   ├── CharacterRepository.kt
│   │   │   ├── MessageRepository.kt
│   │   │   └── ApiRepository.kt
│   │   └── model/                     # Data layer DTOs
│   │       ├── Character.kt
│   │       ├── GameSession.kt
│   │       ├── Message.kt
│   │       └── ApiConfig.kt
│   │
│   ├── domain/                        # Domain Layer (Business Logic)
│   │   ├── usecase/                   # Use cases
│   │   │   ├── CreateCharacterUseCase.kt
│   │   │   ├── StartGameUseCase.kt
│   │   │   ├── SendMessageUseCase.kt
│   │   │   ├── GetGameHistoryUseCase.kt
│   │   │   ├── SaveApiKeyUseCase.kt
│   │   │   └── ExportGameHistoryUseCase.kt
│   │   ├── model/                     # Domain entities
│   │   │   ├── DomainCharacter.kt
│   │   │   ├── DomainMessage.kt
│   │   │   └── GameState.kt
│   │   └── repository/                # Repository interfaces
│   │       ├── ICharacterRepository.kt
│   │       ├── IGameRepository.kt
│   │       ├── IMessageRepository.kt
│   │       └── IApiRepository.kt
│   │
│   ├── presentation/                  # Presentation Layer (UI + Logic)
│   │   ├── ui/
│   │   │   ├── screens/               # Full screens
│   │   │   │   ├── SettingsScreen.kt
│   │   │   │   ├── CharacterCreationScreen.kt
│   │   │   │   ├── ChatScreen.kt      # Main gameplay screen
│   │   │   │   ├── GameListScreen.kt
│   │   │   │   └── Navigation.kt      # NavGraph & routes
│   │   │   ├── components/            # Reusable Compose components
│   │   │   │   ├── MessageBubble.kt
│   │   │   │   ├── InputField.kt
│   │   │   │   ├── CharacterCard.kt
│   │   │   │   ├── SettingsForm.kt
│   │   │   │   └── LoadingIndicator.kt
│   │   │   ├── theme/                 # Material 3 Theme
│   │   │   │   ├── Theme.kt
│   │   │   │   ├── Color.kt
│   │   │   │   └── Typography.kt
│   │   │   └── MainActivity.kt        # Entry point
│   │   ├── viewmodel/                 # MVVM ViewModels
│   │   │   ├── SettingsViewModel.kt
│   │   │   ├── CharacterViewModel.kt
│   │   │   ├── ChatViewModel.kt       # Main gameplay VM
│   │   │   ├── GameListViewModel.kt
│   │   │   └── BaseViewModel.kt       # Base class with common logic
│   │   └── state/                     # UI state classes
│   │       ├── ChatState.kt
│   │       ├── CharacterState.kt
│   │       └── SettingsState.kt
│   │
│   ├── utils/                         # Utility functions
│   │   ├── Constants.kt               # App constants
│   │   ├── Extensions.kt              # Kotlin extensions
│   │   ├── PromptBuilder.kt           # DM system prompt generation
│   │   ├── DiceRoller.kt              # D20, D12, D6 etc. simulation
│   │   ├── FileExporter.kt            # Chat history export
│   │   ├── SecurityUtils.kt           # API key encryption/decryption
│   │   └── Logger.kt                  # Logging utils
│   │
│   └── DnDApplication.kt              # Application class (Hilt setup)
│
├── res/
│   ├── values/
│   │   ├── strings.xml
│   │   ├── colors.xml
│   │   └── themes.xml
│   ├── drawable/
│   └── ...
│
└── AndroidManifest.xml
```

---

## Architecture Layers

### 1. **Data Layer** (`data/`)
- **Local**: Room database for characters, sessions, messages + DataStore for encrypted API keys
- **Remote**: LLM API clients (Anthropic, OpenAI) with SSE streaming support
- **Repository**: Abstractions combining local + remote sources

### 2. **Domain Layer** (`domain/`)
- Business logic isolated from Android framework
- Use cases for specific user actions
- Repository interfaces (implemented by data layer)
- Domain models (independent of UI/DB representation)

### 3. **Presentation Layer** (`presentation/`)
- Jetpack Compose UI (Material 3)
- MVVM with ViewModels + State management
- Navigation between screens
- Theme (light/dark)

### 4. **Utils** (`utils/`)
- Cross-cutting concerns (constants, logging, encryption)
- Prompt building (DM instructions)
- Dice rolling
- File export

---

## Key Components

| Component | Purpose |
|-----------|---------|
| `LlmProvider` | Abstract interface for different LLM APIs |
| `AnthropicApiClient` | Claude API with streaming (SSE) |
| `OpenAiApiClient` | OpenAI API with streaming |
| `PromptBuilder` | Generates DM system prompt from character & context |
| `DiceRoller` | Simulates D20, D12, D6 rolls (deterministic seed or RNG) |
| `FileExporter` | Exports chat history to .txt file |
| `PreferencesManager` | Encrypted storage of API keys |

---

## Dependency Injection (Hilt)

```kotlin
- @HiltViewModel on ViewModels
- Modules for providing:
  * Retrofit instances per API provider
  * Room database
  * DataStore
  * Repository implementations
```

---

## Data Flow Example: "Send Message to DM"

1. User types message in ChatScreen (UI)
2. OnSendClick → ChatViewModel.sendMessage(text)
3. ViewModel calls SendMessageUseCase
4. UseCase:
   - Validates input
   - Retrieves character from CharacterRepository
   - Calls ApiRepository.streamDmResponse()
5. ApiRepository:
   - Builds system prompt via PromptBuilder
   - Calls appropriate LlmProvider.chat() with streaming
6. LlmProvider (Anthropic/OpenAI):
   - Makes HTTP request with SSE
   - Streams tokens back as Flow<String>
7. ViewModel collects stream, updates uiState.currentMessage
8. UI re-composes, showing streaming text in real-time
9. When stream completes:
   - Save message to MessageRepository
   - Update game session timestamp

---

## Next Steps

1. Create Android Studio project structure + build.gradle
2. Implement data layer (Room entities, DAOs, Database)
3. Implement DataStore for API key storage
4. Implement LlmProvider + API clients (Claude, OpenAI with SSE)
5. Implement domain layer (repositories, use cases)
6. Implement ViewModels
7. Implement UI screens + navigation
8. Integration & testing

Proceed? Approve this structure or request changes before we start coding.
