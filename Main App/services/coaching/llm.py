from services.config.workout_config import PROMPT


class LLMCoach:
    def __init__(self, groq_client):
        self.client = groq_client
        self.history = []
        self.system_prompt = PROMPT

    def give_feedback(self, event, issue):
        prompt = f"Event: {event}"

        if issue:
            prompt += f" Form Issue: {issue}"

        messages = [
            {"role": "system", "content": self.system_prompt},
            *self.history[-10:],
            {"role": "user", "content": prompt}
        ]

        try:
            response = self.client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=messages,
                temperature=0.4,
                max_tokens=100
            )

            text = response.choices[0].message.content.strip()
            self.history.append({"role": "assistant", "content": text})
            return text
        except Exception as e:
            # Fallback simple messages if AI is unavailable (e.g. rate limited)
            fallbacks = {
                "workout_started": "Let's go! Start your workout now.",
                "set_completed": "Great job! Set completed.",
                "workout_completed": "Workout finished! Excellent work today.",
                "no_pose_detected": "Please step into the camera frame.",
                "rep_counted": "Rep counted! Keep it up.",
                "ongoing_form_check": f"Watch your form: {issue}" if issue else "Keep pushing, you're doing great!"
            }
            return fallbacks.get(event, "Keep going!")
    