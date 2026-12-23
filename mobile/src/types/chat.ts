export interface PreprocessingDetail {
  original: string;
  case_folded: string;
  cleaned: string;
  normalized: string;
  tokens: string[];
  filtered_tokens: string[];
  stemmed_tokens: string[];
  final_text: string;
}

export interface IntentScore {
  intent: string;
  label: string;
  confidence: number;
}

export interface ChatApiResponse {
  reply: string;
  intent: string;
  label: string;
  confidence: number;
  is_fallback: boolean;
  top_predictions: IntentScore[];
  preprocessing: PreprocessingDetail;
}

export interface VoiceChatApiResponse extends ChatApiResponse {
  transcript: string;
}

export interface HealthApiResponse {
  status: string;
  service: string;
  model_loaded: boolean;
  model_stale?: boolean;
  model_metrics?: {
    accuracy?: number;
    f1_macro?: number;
    cv_accuracy_mean?: number;
    total_samples?: number;
    oos_rejection_rate?: number;
  } | null;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'bot';
  text: string;
  timestamp: string;
  isVoice?: boolean;
  animateTyping?: boolean;
  meta?: {
    intent: string;
    label: string;
    confidence: number;
    is_fallback: boolean;
    top_predictions: IntentScore[];
    preprocessing: PreprocessingDetail;
  };
  isError?: boolean;
}
