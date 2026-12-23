import { AuthForm } from "@/components/auth/auth-form";

export default function LoginPage() {
  const googleEnabled = Boolean(process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET);
  return <AuthForm mode="login" googleEnabled={googleEnabled} />;
}
