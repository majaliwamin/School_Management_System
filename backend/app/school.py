"""School profile. The school name and location were supplied by the project owner.

The supplied school crest is served as an unchanged local PNG asset.
"""
SCHOOL_NAME = 'Abubaker Tayob Girls Islamic Education Center'
SCHOOL_LOCATION = 'Salima, Malawi'
SCHOOL_FORMS = ('Form 1', 'Form 2', 'Form 3', 'Form 4')

# These are invented names, not names collected from the school's actual roll.
DEMO_LEARNERS = (
    ('Aisha','Banda'), ('Fatima','Phiri'), ('Zainab','Zulu'),
    ('Maryam','Mbewe'), ('Khadija','Chirwa'), ('Hafsa','Kumwenda'),
    ('Safiya','Mwale'), ('Sumayya','Tembo'), ('Ruqayya','Kachale'),
    ('Amina','Manda'), ('Halima','Jere'), ('Nusaybah','Gondwe'),
)
DEMO_STAFF = (
    ('ST-001','Aaliyah Banda','Headteacher','Administration'),
    ('ST-002','Nafisa Phiri','Teacher','Science'),
    ('ST-003','Martha Zulu','Teacher','Mathematics'),
    ('ST-004','Sakina Mbewe','Teacher','Languages'),
    ('ST-005','Ruth Chirwa','Bursar','Finance'),
)


def profile():
    return {'name': SCHOOL_NAME, 'location': SCHOOL_LOCATION,
            'forms': list(SCHOOL_FORMS), 'logo_url': '/assets/school-logo.png?v=0.5.2'}
