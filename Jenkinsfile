// CI/CD for domainops-web
//   checkout -> build + Trivy repo scan (in parallel) -> unit + smoke tests ->
//   Trivy image scan -> push to Docker Hub -> update the GitOps repo (Argo CD deploys from there)
pipeline {
  agent any

  options {
    timestamps()                                    // time on every log line
    disableConcurrentBuilds()                       // one build at a time: builds share the GitOps repo
    buildDiscarder(logRotator(numToKeepStr: '20'))  // keep the last 20 builds
    timeout(time: 30, unit: 'MINUTES')              // stop a build that hangs
  }

  triggers {
    // GitHub can't reach Jenkins on your PC, so Jenkins checks for new commits itself, about every 5 minutes
    pollSCM('H/5 * * * *')
  }

  environment {
    APP_NAME    = 'domainops-web'                            // image, Helm release and GitOps file name
    DEPARTMENT  = 'digital'                                  // = Kubernetes namespace
    ENV_NAME    = 'dev'                                      // the environment this pipeline deploys to
    GITOPS_REPO = 'https://github.com/Aiselh/gitopspj.git'
    IMAGE_TAG   = "${env.BUILD_NUMBER}"                      // every build gets its own image tag
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm                                         // the commit this build was started for
      }
    }

    stage('Build & Scan') {
      parallel {
        stage('Docker build') {
          steps {
            // The base image is private on ghcr.io: log in just for the build, then log out
            withCredentials([usernamePassword(credentialsId: 'ghcr-read',
                usernameVariable: 'GHCR_USER', passwordVariable: 'GHCR_TOKEN')]) {
              sh '''
                export DOCKER_CONFIG="$(mktemp -d)"      # private, throwaway login store for this step only
                trap 'rm -rf "$DOCKER_CONFIG"' EXIT       # deleted when the step ends, even on failure
                echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
                docker build --pull -t "$APP_NAME:$IMAGE_TAG" .
              '''
            }
          }
        }
        stage('Trivy: repo scan') {
          steps {
            // Outside withCredentials on purpose: no tokens in the scanner's environment
            sh '''
              trivy fs --scanners vuln,secret,misconfig --format json --output trivy-fs.json .
              trivy fs --scanners vuln,secret,misconfig --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 .
            '''
          }
        }
      }
    }

    stage('Test') {
      steps {
        sh '''
          # Unit tests (pytest) run inside the image that was just built
          docker build -f Dockerfile.test --build-arg IMAGE="$APP_NAME:$IMAGE_TAG" -t "$APP_NAME-test:$IMAGE_TAG" .

          # Smoke test: start the real image and call it from inside the container (no host port, so nothing can clash)
          docker run -d --name "smoke-$BUILD_NUMBER" "$APP_NAME:$IMAGE_TAG"
          ok=no
          for i in $(seq 1 20); do
            if docker exec "smoke-$BUILD_NUMBER" python -c "import urllib.request; urllib.request.urlopen('http://localhost:5001/healthz')" 2>/dev/null; then
              ok=yes; break
            fi
            sleep 1
          done
          if [ "$ok" != yes ]; then
            echo "Smoke test failed: no answer on /healthz"; docker logs "smoke-$BUILD_NUMBER"; exit 1
          fi
          docker exec "smoke-$BUILD_NUMBER" python -c "import json, urllib.request; b = json.load(urllib.request.urlopen('http://localhost:5001/')); assert 'domainops' in b['message'], b; print('Smoke test passed:', b['message'])"
        '''
      }
      post {
        always {
          sh 'docker rm -f "smoke-$BUILD_NUMBER" >/dev/null 2>&1 || true'
        }
      }
    }

    stage('Deploy') {
      stages {
        stage('Trivy: image scan') {
          steps {
            // The gate before anything leaves this machine
            sh '''
              trivy image --format json --output trivy-image.json "$APP_NAME:$IMAGE_TAG"
              trivy image --format cyclonedx --output sbom-cyclonedx.json "$APP_NAME:$IMAGE_TAG"   # what's inside the image
              trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 "$APP_NAME:$IMAGE_TAG"
            '''
          }
        }
        stage('Push to Docker Hub') {
          steps {
            withCredentials([usernamePassword(credentialsId: 'dockerhub',
                usernameVariable: 'DOCKERHUB_USER', passwordVariable: 'DOCKERHUB_TOKEN')]) {
              sh '''
                export DOCKER_CONFIG="$(mktemp -d)"      # private, throwaway login store for this step only
                trap 'rm -rf "$DOCKER_CONFIG"' EXIT
                echo "$DOCKERHUB_TOKEN" | docker login -u "$DOCKERHUB_USER" --password-stdin
                docker tag "$APP_NAME:$IMAGE_TAG" "$DOCKERHUB_USER/$APP_NAME:$IMAGE_TAG"
                docker tag "$APP_NAME:$IMAGE_TAG" "$DOCKERHUB_USER/$APP_NAME:latest"
                docker push "$DOCKERHUB_USER/$APP_NAME:$IMAGE_TAG"
                docker push "$DOCKERHUB_USER/$APP_NAME:latest"
              '''
            }
          }
        }
        stage('Update GitOps repo') {
          steps {
            withCredentials([
              usernamePassword(credentialsId: 'dockerhub',
                usernameVariable: 'DOCKERHUB_USER', passwordVariable: 'DOCKERHUB_TOKEN'),
              usernamePassword(credentialsId: 'gitops-push',
                usernameVariable: 'GIT_USER', passwordVariable: 'GIT_TOKEN')
            ]) {
              sh '''
                # git asks this helper for the login at push time, so the token is never written to disk
                git_auth() {
                  git -c credential.helper= \
                      -c credential.helper='!f() { echo "username=$GIT_USER"; echo "password=$GIT_TOKEN"; }; f' "$@"
                }

                rm -rf gitops
                git_auth clone --depth 1 "$GITOPS_REPO" gitops

                # Render the chart for this environment with the new tag: systems/<department>/<env>/<app>.yaml
                target="gitops/systems/$DEPARTMENT/$ENV_NAME/$APP_NAME.yaml"
                mkdir -p "$(dirname "$target")"
                helm template "$APP_NAME" ./helmchart \
                  -f "helmchart/values-$ENV_NAME.yaml" \
                  --set image.repository="$DOCKERHUB_USER/$APP_NAME" \
                  --set image.tag="$IMAGE_TAG" \
                  > "$target"

                cd gitops
                git config user.name "Jenkins (domainops-web)"
                git config user.email "jenkins@users.noreply.github.com"
                git add "systems/$DEPARTMENT/$ENV_NAME/$APP_NAME.yaml"
                if git diff --cached --quiet; then
                  echo "GitOps file unchanged, nothing to commit"
                else
                  git commit -m "$ENV_NAME: $APP_NAME $IMAGE_TAG (Jenkins build $BUILD_NUMBER)"
                  git_auth push origin HEAD:main
                fi
              '''
            }
          }
        }
      }
    }
  }

  post {
    always {
      archiveArtifacts artifacts: 'trivy-*.json, sbom-*.json', allowEmptyArchive: true   // scan reports and SBOM
      sh '''
        docker image rm "$APP_NAME-test:$IMAGE_TAG" >/dev/null 2>&1 || true
        docker logout ghcr.io >/dev/null 2>&1 || true
        docker logout >/dev/null 2>&1 || true
      '''
      cleanWs()                                                            // empty the workspace for the next build
    }
    success {
      echo "Deployed ${env.APP_NAME}:${env.IMAGE_TAG} to ${env.DEPARTMENT}/${env.ENV_NAME} through GitOps"
    }
    failure {
      echo 'Pipeline failed: open the red stage, and the archived Trivy reports if a scan stopped it'
    }
  }
}