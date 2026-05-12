import streamlit as st
import time
from services.config.workout_config import METRICS_FIELDS
from services.persistence.exercise_repository import add_exercise


def sync_metrics_update(context):
    if not context or not hasattr(context, "state") or not context.state.playing:
        return
    
    processor = getattr(context, "video_processor", None)

    if not processor:
        return 
    
    exercise = st.session_state.get("exercise_type")

    if not exercise:
        return
    
    processor.set_exercise(exercise)
    latest_metrics = processor.get_latest_metrics()

    if not latest_metrics:
        return
    
    reps = latest_metrics.get("reps", 0)

    if reps is None:
        reps = 0
        
    # Potential feedback collector
    potential_feedback = [] # List of (priority, result)

    if reps is not None and reps > st.session_state.reps:
        if st.session_state.get("voice_pipeline"):
            res = st.session_state.voice_pipeline.process_event(
                event="rep_counted",
                exercise=exercise,
                metrics={"reps": reps}
            )
            if res:
                potential_feedback.append((5, res))
                
    st.session_state.reps = reps

    fields = METRICS_FIELDS.get(exercise)

    if not fields:
        return 

    for key, default in fields.items():
        st.session_state[key] = latest_metrics.get(key, default)

    reps_per_set = st.session_state.get("reps_per_set", 0)
    target_sets = st.session_state.get("target_sets", 0)

    if reps is not None and reps_per_set > 0 and target_sets > 0:
        sets_completed = reps // reps_per_set
        current_set_reps = reps % reps_per_set
        workout_completed = sets_completed >= target_sets 
    else:
        sets_completed = 0
        current_set_reps = 0
        workout_completed = False

    st.session_state.sets_completed = sets_completed
    st.session_state.current_set_reps = current_set_reps
    st.session_state.workout_completed = workout_completed

    last_saved_sets = st.session_state.get("last_saved_sets_completed", 0)

    if target_sets > 0 and reps_per_set > 0 and sets_completed > last_saved_sets:
        newly_completed = sets_completed - last_saved_sets
        now_ts = time.time()
        started_at = st.session_state.get("set_cycle_started_at", now_ts)
        time_taken = now_ts - started_at
        user_id = st.session_state.get("user_id", 0)

        add_exercise(user_id, exercise, newly_completed * reps_per_set, newly_completed, time_taken)

        if st.session_state.get("voice_pipeline"):
            res = st.session_state.voice_pipeline.process_event(
                event="set_completed",
                exercise=exercise,
                metrics=latest_metrics,
            )
            if res:
                potential_feedback.append((2, res))

        st.session_state.set_cycle_started_at = now_ts
        st.session_state.last_saved_sets_completed = sets_completed

    if workout_completed and not st.session_state.get("last_notified_workout_complete", False):
        st.session_state.last_notified_workout_complete = True

        if st.session_state.get("voice_pipeline"):
            res = st.session_state.voice_pipeline.process_event(
                event="workout_completed",
                exercise=exercise,
                metrics=latest_metrics,
            )
            if res:
                potential_feedback.append((1, res))
                
    pose_detected = latest_metrics.get("pose_detected", True)
    
    if not pose_detected and st.session_state.get("voice_pipeline"):
        res = st.session_state.voice_pipeline.process_event(
            event="no_pose_detected",
            exercise=exercise,
            metrics={"issue": "No pose detected! Please step into the camera frame."},
        )
        if res:
            potential_feedback.append((3, res))

    if st.session_state.get("voice_pipeline"):
        res = st.session_state.voice_pipeline.process_event(
            event="ongoing_form_check",
            exercise=exercise,
            metrics=latest_metrics,
        )
        if res:
            # Check if it's an issue or encouragement
            # _find_form_issue logic is inside voice_pipeline, but we can infer it
            # Actually, let's just assign 4 (issue) or 6 (encouragement)
            # For simplicity, we'll use 4 and let the voice_pipeline cooldown handle frequency
            potential_feedback.append((4, res))

    # Pick the highest priority feedback (lowest priority number)
    if potential_feedback:
        potential_feedback.sort(key=lambda x: x[0])
        voice, text, audio_id = potential_feedback[0][1]
        st.session_state.audio_to_play = voice
        st.session_state.coach_feedback = text
        st.session_state.current_audio_id = audio_id


def finalize_workout_storage():
    user_id = st.session_state.get("user_id", 0)
    exercise = st.session_state.get("exercise_type")
    reps = st.session_state.get("reps", 0)
    last_saved_sets = st.session_state.get("last_saved_sets_completed", 0)
    reps_per_set = st.session_state.get("reps_per_set", 0)
    
    if not exercise or user_id == 0:
        return

    saved_reps = last_saved_sets * reps_per_set
    unsaved_reps = reps - saved_reps
    
    if unsaved_reps > 0:
        now_ts = time.time()
        started_at = st.session_state.get("set_cycle_started_at", now_ts)
        time_taken = now_ts - started_at
        
        # Calculate sets to add (could be partial, but DB is integer, so we'll floor/round)
        # For simplicity, we'll save the reps and any completed sets in this batch
        newly_completed_sets = unsaved_reps // reps_per_set if reps_per_set > 0 else 0
        
        add_exercise(user_id, exercise, unsaved_reps, newly_completed_sets, int(time_taken))
        
        # Update last saved to prevent double saving if sync_metrics_update runs again
        st.session_state.last_saved_sets_completed = reps / reps_per_set if reps_per_set > 0 else 0
