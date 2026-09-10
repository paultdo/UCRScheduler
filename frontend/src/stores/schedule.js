import { defineStore } from 'pinia'
import axios from "axios"
import { ref, watch } from 'vue'

export const useSchedulesStore = defineStore('schedules', () => {
    const courses = ref([])
    const termCode = ref("202640")
    const primary = ref("earliest_end_time")
    const secondary = ref([])
    const schedules = ref([])
    const currentIndex = ref(0)
    const loading = ref(false)
    const error = ref(null)
    const limit = ref(20)
    const openOnly = ref(true)
    const includeWaitlist = ref(false)
    const useRmp = ref(true)
    const professorDetails = ref({})
    const warnings = ref([])
    const instructors = ref([])
    const professorRatings = ref({})
    try {
        const saved = JSON.parse(localStorage.getItem('ucr-professor-ratings') || '{}')
        professorRatings.value = Object.fromEntries(Object.entries(saved).filter(([name, score]) =>
            name.trim() && typeof score === 'number' && score >= 1 && score <= 5))
    } catch { /* Ratings remain usable when browser storage is unavailable. */ }
    watch(professorRatings, value => {
        try { localStorage.setItem('ucr-professor-ratings', JSON.stringify(value)) } catch { /* Storage may be disabled. */ }
    }, { deep: true })

    function setProfessorRating(name, value) {
        const score = Number(value)
        if (value === '' || !Number.isFinite(score) || score < 1 || score > 5) {
            delete professorRatings.value[name]
        } else {
            professorRatings.value[name] = score
        }
    }

    async function fetchSchedules(refreshData = false) {

        loading.value = true
        error.value = null
        warnings.value = []
        try {
            const response = await axios.post('/api/schedule', {
                courses: courses.value,
                term_code: termCode.value,
                primary: primary.value,
                secondary: secondary.value,
                limit: limit.value,
                open_only: openOnly.value,
                include_waitlist: includeWaitlist.value,
                refresh_data: refreshData === true,
                use_rmp: useRmp.value,
                professor_ratings: professorRatings.value
            })
            schedules.value = response.data["schedules"]
            instructors.value = response.data.instructors || []
            professorDetails.value = response.data.professor_details || {}
            warnings.value = response.data.warnings || []
            currentIndex.value = 0
            if (!schedules.value.length) error.value = 'No conflict-free schedules match these courses and preferences.'
        } catch(e) {
            schedules.value = []
            const detail = e.response?.data?.detail
            if(Array.isArray(detail)) {
                error.value = detail.map(d => d.msg).join(', ')
            } else {
                error.value = detail || (e.response ? "The local server could not complete the request." : "Cannot reach the local server. Start the app with npm run dev from the repository root.")
            }

        } finally {
            loading.value = false
        }

    }

    return {
        courses,
        termCode,
        primary,
        secondary,
        schedules,
        currentIndex,
        loading,
        error,
        limit,
        openOnly,
        includeWaitlist,
        useRmp,
        professorDetails,
        warnings,
        instructors,
        professorRatings,
        setProfessorRating,
        fetchSchedules
    }
})
