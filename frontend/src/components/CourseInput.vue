<script setup>
import { useSchedulesStore } from "../stores/schedule"
import { ref } from 'vue'
import { TERMS } from "../utils/terms"

const store = useSchedulesStore()
const courseCode = ref("")

function addCourse() {
    if (!store.courses.includes(courseCode.value.trim()) && courseCode.value.trim() !== "") {
        store.courses.push(courseCode.value.trim())
    }
    courseCode.value = ""
}

function deleteCourse(deletedCourse) {
    store.courses = store.courses.filter(course => course !== deletedCourse)
}
</script>

<template>
    <div class="card shadow-sm">
        <div class="card-body">
            <h5 class="card-title mb-3">Build Your Schedule</h5>

            <div v-if="store.error" class="alert alert-danger" role="alert">
                {{ store.error }}
            </div>

            <ul class="list-group mb-3" v-if="store.courses.length > 0">
                <li class="list-group-item d-flex justify-content-between align-items-center" v-for="course in store.courses" :key="course">
                    <span>{{ course }}</span>
                    <button class="btn btn-sm btn-danger" @click="deleteCourse(course)">✕</button>
                </li>
            </ul>

            <form @submit.prevent>
                <div class="row g-2 align-items-end mb-3">
                    <div class="col">
                        <label for="courseCode" class="form-label">Course</label>
                        <input type="text" class="form-control" id="courseCode" placeholder="e.g. CS010A" v-model="courseCode">
                    </div>
                    <div class="col-auto">
                        <button type="button" class="btn btn-outline-primary" @click="addCourse">Add Course</button>
                    </div>
                </div>

                <div class="mb-3">
                    <label for="termCode" class="form-label">Term Code</label>
                    <select name="termCode" class="form-select" id="termCode" v-model="store.termCode">
                        <option v-for="term in TERMS" :value="term.code">{{ term.label }}</option>
                    </select>
                </div>

                <div class="mb-3">
                    <div class="form-check mb-2">
                        <input id="openOnly" class="form-check-input" type="checkbox" v-model="store.openOnly" aria-describedby="availabilityHelp">
                        <label for="openOnly" class="form-check-label">Only include sections with open seats</label>
                    </div>
                    <p id="availabilityHelp" class="form-text">Applies to lectures, labs, and discussions. Seat counts use cached UCR data and may change before registration.</p>
                    <label for="primary" class="form-label">Rank by</label>
                    <select id="primary" class="form-select" v-model="store.primary" required>
                        <option value="earliest_end_time">Earliest End Time</option>
                        <option value="latest_start_time">Latest Start Time</option>
                        <option value="highest_professor_rating">Highest professor rating</option>
                    </select>
                </div>

                <div class="mb-4">
                    <label for="secondary" class="form-label">Also prefer (ctrl/cmd + click for multiple)</label>
                    <select v-model="store.secondary" id="secondary" class="form-select" multiple>
                        <option value="fewest_gaps">Fewest gaps</option>
                        <option value="fewest_days">Fewest days</option>
                        <option value="highest_professor_rating">Highest professor rating</option>
                    </select>
                </div>

                <details class="mb-3">
                    <summary>Professor ratings (entered by you)</summary>
                    <p class="form-text">Fetch courses to see all eligible instructors. Enter ratings from 1 to 5, choose “Highest professor rating,” then fetch again to apply. Ratings are saved in this browser; they are not automatically fetched from a review site.</p>
                    <p class="form-text">Ranking uses the average of rated instructors, counted once each. Unrated instructors are omitted from the average; entirely unrated schedules come last.</p>
                    <p v-if="!store.instructors.length" class="text-muted">Instructor names will appear after fetching courses.</p>
                    <div v-for="(name, index) in store.instructors" :key="name" class="mb-2">
                        <label :for="`rating-${index}`" class="form-label">{{ name }}</label>
                        <input :id="`rating-${index}`" type="number" min="1" max="5" step="0.1" class="form-control" placeholder="Unrated" :value="store.professorRatings[name] ?? ''" @change="store.setProfessorRating(name, $event.target.value)">
                    </div>
                </details>

                <button class="btn btn-primary w-100" @click="store.fetchSchedules()" :disabled="store.loading">
                    <span v-if="store.loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                    {{ store.loading ? 'Loading...' : 'Fetch Courses' }}
                </button>
            </form>
        </div>
    </div>
</template>
