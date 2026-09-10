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
            <div v-for="warning in store.warnings" :key="warning" class="alert alert-warning" role="status">{{ warning }}</div>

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
                        <label for="openOnly" class="form-check-label">Only include unreserved open seats</label>
                    </div>
                    <div class="form-check mb-2">
                        <input id="includeWaitlist" class="form-check-input" type="checkbox" v-model="store.includeWaitlist" :disabled="!store.openOnly">
                        <label for="includeWaitlist" class="form-check-label">Also include waitlist opportunities</label>
                    </div>
                    <p id="availabilityHelp" class="form-text">Uncheck the open-seat filter to see all sections, including reserved-only and full options. Reserved-seat eligibility must be checked in R’Web. Counts refresh after five minutes.</p>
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

                <div class="form-check mb-3">
                    <input id="useRmp" class="form-check-input" type="checkbox" v-model="store.useRmp">
                    <label for="useRmp" class="form-check-label">Look up Rate My Professors ratings automatically</label>
                </div>
                <details class="mb-3">
                    <summary>Professor ratings and optional overrides</summary>
                    <p class="form-text">Ratings are matched to UCR professors after fetching. Choose “Highest professor rating” to rank by them. Optional scores below override automatic ratings; clear a score to use RMP again, then fetch to apply.</p>
                    <p class="form-text">Ranking uses the average of rated instructors, counted once each. Unrated instructors are omitted from the average; entirely unrated schedules come last.</p>
                    <p v-if="!store.instructors.length" class="text-muted">Instructor names will appear after fetching courses.</p>
                    <div v-for="(name, index) in store.instructors" :key="name" class="mb-2">
                        <label :for="`rating-${index}`" class="form-label">{{ name }}</label>
                        <div v-if="store.professorDetails[name]" class="small mb-1">
                            <a :href="store.professorDetails[name].url || store.professorDetails[name].search_url" target="_blank" rel="noopener noreferrer">Rate My Professors</a>:
                            {{ store.professorDetails[name].score == null ? 'No verified rating' : `${store.professorDetails[name].score} / 5` }}
                        </div>
                        <input :id="`rating-${index}`" type="number" min="1" max="5" step="0.1" class="form-control" placeholder="Optional override (1–5)" :value="store.professorRatings[name] ?? ''" @change="store.setProfessorRating(name, $event.target.value)">
                    </div>
                </details>

                <button class="btn btn-primary w-100" @click="store.fetchSchedules()" :disabled="store.loading">
                    <span v-if="store.loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                    {{ store.loading ? 'Loading...' : 'Fetch Courses' }}
                </button>
                <button type="button" class="btn btn-outline-secondary w-100 mt-2" @click="store.fetchSchedules(true)" :disabled="store.loading || !store.courses.length">Refresh UCR seat counts</button>
            </form>
        </div>
    </div>
</template>
