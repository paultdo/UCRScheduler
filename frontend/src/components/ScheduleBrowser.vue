<script setup>
import { useSchedulesStore } from '../stores/schedule';
import ScheduleGrid from './ScheduleGrid.vue';
import { computed, ref } from 'vue';
const store = useSchedulesStore()
const availabilityLabels = {
    open: 'Unreserved seats open', waitlist: 'Waitlist available',
    reserved_only: 'Reserved seats only', waitlist_full: 'Waitlist full / seats held',
    closed: 'Closed', unknown: 'Availability unverified',
}
const ratingLabels = {
    not_found: 'No verified name match', ambiguous: 'Multiple matches — check RMP',
    unrated: 'No reviews yet', unavailable: 'RMP unavailable', deferred: 'Lookup pending — fetch again',
}
function checkedAt(value) { return value ? new Date(value * 1000).toLocaleString() : 'Unknown' }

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
                        <caption>Seat counts can change before registration. Waitlist options are planning possibilities; join only the linked activity offering a waitlist. Confirm reserved-seat eligibility and registration in R’Web.</caption>
                        <thead><tr><th scope="col">Section</th><th scope="col">Instructor</th><th scope="col">Seats and waitlist</th><th scope="col">Professor rating</th></tr></thead>
                        <tbody>
                            <tr v-for="section in store.schedules[store.currentIndex].flat()" :key="section.id">
                                <td>{{ section.course_code }} {{ section.scheduleTypeDescription }} ({{ section.crn }})</td>
                                <td>{{ section.instructor || 'To be announced' }}</td>
                                <td>
                                    {{ section.enrollment }} / {{ section.maximumEnrollment }} enrolled
                                    <strong class="d-block">{{ availabilityLabels[section.availability_status] || 'Availability unverified' }}</strong>
                                    <span class="d-block">Unreserved: {{ section.seatsAvailableUnreserved ?? '?' }} / {{ section.maximumEnrollmentUnreserved ?? '?' }} remaining</span>
                                    <span class="d-block">Reserved: {{ section.seatsAvailableReserved ?? '?' }} / {{ section.maximumEnrollmentReserved ?? '?' }} remaining</span>
                                    <span class="d-block">Waitlist: {{ section.waitCount ?? '?' }} / {{ section.waitCapacity ?? '?' }} filled; {{ section.waitAvailableUnreserved ?? '?' }} unreserved spaces</span>
                                    <span v-if="section.reservedSeatSummary" class="d-block">Reserved waitlist: {{ section.reservedSeatSummary.waitAvailableReserved ?? '?' }} / {{ section.reservedSeatSummary.waitCapacityReserved ?? '?' }} spaces remaining</span>
                                    <small class="d-block text-muted">Updated {{ checkedAt(section.availability_updated_at) }}{{ section.availability_stale ? ' (stale)' : '' }}</small>
                                </td>
                                <td>
                                    <span>{{ section.professor_rating == null ? (ratingLabels[section.professor_details?.status] || 'Unrated') : `${section.professor_rating.toFixed(1)} / 5` }}</span>
                                    <small v-if="section.professor_rating_source === 'manual'" class="d-block">Your override</small>
                                    <template v-if="section.professor_details">
                                        <a class="d-block" :href="section.professor_details.url || section.professor_details.search_url" target="_blank" rel="noopener noreferrer">Rate My Professors</a>
                                        <small v-if="section.professor_details.num_ratings != null" class="d-block">{{ section.professor_details.num_ratings }} reviews</small>
                                        <small v-if="section.professor_details.status === 'stale'" class="d-block">Cached rating — refresh unavailable</small>
                                    </template>
                                </td>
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
