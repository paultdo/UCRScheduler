<script setup>
import { useSchedulesStore } from '../stores/schedule';
import ScheduleGrid from './ScheduleGrid.vue';
import { computed, ref } from 'vue';
const store = useSchedulesStore()

function decrement() {
    if (store.currentIndex > 0) {
        store.currentIndex--
    }
}

function increment() {
    if (store.currentIndex < store.schedules.length - 1) {
        store.currentIndex++
    }
}

const crnList = computed(() => {
    const currentSchedule = store.schedules[store.currentIndex]
    if(!currentSchedule) {
        return []
    }

    const crns = []
    for(const bundle of currentSchedule) {
        for(const section of bundle) {
            crns.push(section.crn)
        }
    }

    return crns
})

const justCopied = ref(false)

function copyCrns() {
    const text = crnList.value.join(', ')
    navigator.clipboard.writeText(text)

    justCopied.value = true
    setTimeout(() => { justCopied.value = false }, 2000)
}
</script>

<template>
    <div class="card shadow-sm h-100">
        <div class="card-body">
            <div v-if="store.schedules.length > 0">
                <div class="d-flex justify-content-between align-items-center mb-3">
                    <h5 class="card-title mb-0">Schedule Preview</h5>
                    <div class="d-flex align-items-center gap-3">
                        <button class="btn btn-outline-secondary btn-sm" @click="decrement" :disabled="store.currentIndex === 0">&laquo; Prev</button>
                        <span class="text-muted small">{{ store.currentIndex + 1 }} of {{ store.schedules.length }}</span>
                        <button class="btn btn-outline-secondary btn-sm" @click="increment" :disabled="store.currentIndex === store.schedules.length - 1">Next &raquo;</button>
                        <button class="btn btn-outline-success btn-sm" @click="copyCrns">
                            {{ justCopied ? 'Copied!' : 'Copy CRNs' }}
                        </button>
                    </div>
                </div>

                <ScheduleGrid :schedule="store.schedules[store.currentIndex]" />
                <div class="table-responsive mt-3">
                    <table class="table table-sm align-middle">
                        <caption>Seat counts are cached UCR data. Ratings are entered by you.</caption>
                        <thead><tr><th scope="col">Section</th><th scope="col">Instructor</th><th scope="col">Seats</th><th scope="col">Your rating</th></tr></thead>
                        <tbody>
                            <tr v-for="section in store.schedules[store.currentIndex].flat()" :key="section.id">
                                <td>{{ section.course_code }} {{ section.scheduleTypeDescription }} ({{ section.crn }})</td>
                                <td>{{ section.instructor || 'To be announced' }}</td>
                                <td>
                                    {{ section.enrollment }} / {{ section.maximumEnrollment }} enrolled
                                    <span class="d-block">{{ section.seatsAvailable > 0 && section.enrollment < section.maximumEnrollment ? `${section.seatsAvailable} open` : 'Full' }}</span>
                                </td>
                                <td>{{ section.professor_rating == null ? 'Unrated' : `${section.professor_rating.toFixed(1)} / 5` }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
            <div v-else class="text-center text-muted py-5">
                <p class="mb-0">No schedules yet — add some courses and hit Fetch Courses.</p>
            </div>
        </div>
    </div>
</template>
